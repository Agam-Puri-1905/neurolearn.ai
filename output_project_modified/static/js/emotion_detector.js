/**
 * NeuroLearn AI — Emotion Detector Module
 * Real-time webcam face expression detection using face-api.js, entirely in the browser.
 * Video never leaves the device: only a mood word (focused, bored, distracted, stressed, anxious)
 * is sent to the server. The student sees only that the camera is on, never a mood label.
 */

class EmotionDetector {
    constructor(options = {}) {
        this.videoElement = null;
        this.containerElement = null;

        // Detection state
        this.isRunning = false;
        this.isModelLoaded = false;
        this.stream = null;
        this.detectionInterval = null;

        // Emotion tracking
        this.currentState = 'initializing';
        this.emotionHistory = [];         // Rolling window
        this.historySize = 4;             // Smooth over 4 readings

        // Sustained state tracking
        this.sustainedState = null;
        this.sustainedStartTime = null;
        this.sustainedThresholdMs = 30000;
        this.hasFiredSustained = false;

        // Logging
        this.logInterval = null;
        this.logFrequencyMs = 10000;
        this.chapterId = options.chapterId || null;
        this.topicId = options.topicId || null;

        // Callbacks
        this.onStateChange = options.onStateChange || null;
        this.onReady = options.onReady || null;

        // UI refs
        this.statusBadge = null;
    }

    async init(containerSelector = '#emotion-detector-container') {
        try {
            console.log('🎥 [EMOTION] Initializing emotion detector...');

            this.containerElement = document.querySelector(containerSelector);
            if (!this.containerElement) {
                console.error('✗ [EMOTION] Container not found:', containerSelector);
                return false;
            }

            this._buildUI();
            this._showStatus('starting');

            await this._loadModels();

            this.isModelLoaded = true;

            await this._startCamera();
            this._startDetection();
            this._startLogging();

            this.isRunning = true;
            this._showStatus('on');

            if (this.onReady) this.onReady();

            console.log('✓ [EMOTION] Emotion detector initialized successfully');
            return true;

        } catch (error) {
            console.error('✗ [EMOTION] Initialization failed:', error);
            this._showStatus('unavailable');
            return false;
        }
    }

    _buildUI() {
        this.containerElement.innerHTML = `
            <div class="emotion-detector-wrapper">
                <div class="emotion-camera-container">
                    <video id="emotion-video" autoplay muted playsinline aria-hidden="true"></video>
                </div>
                <p id="emotion-camera-status" class="emotion-camera-status" role="status">
                    <span class="emotion-camera-dot" aria-hidden="true"></span><span id="emotion-camera-text"></span>
                </p>
                <button type="button" id="emotion-camera-toggle" class="emotion-camera-toggle">Turn camera off</button>
            </div>
        `;
        this.videoElement = document.getElementById('emotion-video');
        this.statusBadge = document.getElementById('emotion-camera-status');
        document.getElementById('emotion-camera-toggle').addEventListener('click', () => this.toggleCamera());
    }

    async _loadModels() {
        const MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.12/model/';
        console.log('📦 [EMOTION] Loading face detection models...');

        await Promise.all([
            faceapi.nets.tinyFaceDetector.loadFromUri(MODEL_URL),
            faceapi.nets.faceExpressionNet.loadFromUri(MODEL_URL),
            // NEW: Added landmark net to track head movements (looking away)
            faceapi.nets.faceLandmark68TinyNet.loadFromUri(MODEL_URL)
        ]);

        console.log('✓ [EMOTION] Models loaded successfully');
    }

    async _startCamera() {
        console.log('📷 [EMOTION] Requesting camera access...');
        try {
            this.stream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 320 }, height: { ideal: 240 }, facingMode: 'user', frameRate: { ideal: 15 } },
                audio: false
            });
            this.videoElement.srcObject = this.stream;

            return new Promise((resolve) => {
                this.videoElement.onloadedmetadata = () => resolve();
            });
        } catch (error) {
            console.warn('⚠️ [EMOTION] Camera access denied or unavailable:', error.message);
            throw new Error(`Camera unavailable: ${error.message}`);
        }
    }

    _startDetection() {
        // Reduced interval from 2000ms to 1000ms to catch quick glances away
        this.detectionInterval = setInterval(async () => {
            if (!this.isRunning || !this.videoElement || this.videoElement.paused) return;

            try {
                const detections = await faceapi
                    .detectSingleFace(this.videoElement, new faceapi.TinyFaceDetectorOptions({
                        inputSize: 224,
                        scoreThreshold: 0.3 // Lowered slightly so it can track you even if you turn sideways
                    }))
                    .withFaceLandmarks(true) // true = use tiny landmarks
                    .withFaceExpressions();

                if (detections) {
                    const distractionScore = this._calculateHeadPoseDistraction(detections.landmarks);
                    this._processExpressions(detections.expressions, distractionScore);
                } else {
                    // No face: the student may be writing or away. A comic can't help with that,
                    // so this never changes the lesson and is not recorded.
                    this._updateState('away', 0);
                }
            } catch (error) {
                console.warn('⚠️ [EMOTION] Detection error:', error.message);
            }
        }, 1000);
    }

    /**
     * NEW: Calculates if you are looking away based on facial geometry
     */
    _calculateHeadPoseDistraction(landmarks) {
        const jaw = landmarks.getJawOutline();
        const nose = landmarks.getNose();

        const leftEdge = jaw[0];
        const rightEdge = jaw[16];
        const chin = jaw[8];
        const noseBridge = nose[0];
        const noseTip = nose[3];

        // 1. Yaw (Looking Left/Right)
        const noseToLeft = noseTip.x - leftEdge.x;
        const noseToRight = rightEdge.x - noseTip.x;
        // If the nose is super close to one edge, you're turned sideways
        const yawRatio = Math.max(noseToLeft, noseToRight) / Math.max(0.1, Math.min(noseToLeft, noseToRight));

        // 2. Pitch (Looking Up/Down)
        const upperFace = noseTip.y - noseBridge.y;
        const lowerFace = chin.y - noseTip.y;
        const pitchRatio = Math.max(upperFace, lowerFace) / Math.max(0.1, Math.min(upperFace, lowerFace));

        let distractionScore = 0;

        // Normal straight-on ratio is ~1.0 to 1.3. 
        if (yawRatio > 1.8) distractionScore += (yawRatio - 1.8) * 0.4; // Sideways
        if (pitchRatio > 2.2) distractionScore += (pitchRatio - 2.2) * 0.3; // Up/Down

        return Math.min(1, distractionScore); // Clamp at 100%
    }

    _processExpressions(expressions, physicalDistractionScore) {
        const { angry, disgusted, fearful, happy, neutral, sad, surprised } = expressions;

        // Rebalanced Weights: Neutral no longer completely dominates
        // Physical distraction actively subtracts from focus
        const states = {
            focused: Math.max(0, (neutral * 0.75 + happy * 0.2) * (1 - physicalDistractionScore)),

            bored: Math.max(0, (sad * 0.5 + neutral * 0.25 + disgusted * 0.1) * (1 - physicalDistractionScore)),

            stressed: Math.max(0, (angry * 0.6 + disgusted * 0.3) * (1 - physicalDistractionScore)),

            anxious: Math.max(0, (fearful * 0.6 + surprised * 0.4 + sad * 0.2) * (1 - physicalDistractionScore)),

            // Distracted is driven by the physical head pose score + extreme surprise
            distracted: Math.min(1, physicalDistractionScore + (surprised * 0.3))
        };

        // Push to history
        this.emotionHistory.push(states);
        if (this.emotionHistory.length > this.historySize) {
            this.emotionHistory.shift();
        }

        // Average over history
        const avgStates = { focused: 0, bored: 0, stressed: 0, anxious: 0, distracted: 0 };
        for (const reading of this.emotionHistory) {
            for (const key in avgStates) {
                avgStates[key] += reading[key] / this.emotionHistory.length;
            }
        }

        // Determine dominant state
        let dominantState = 'focused';
        let maxScore = 0;
        for (const [state, score] of Object.entries(avgStates)) {
            if (score > maxScore) {
                maxScore = score;
                dominantState = state;
            }
        }

        // Lowered threshold to allow secondary states to trigger more naturally
        if (dominantState !== 'focused' && maxScore < 0.20) {
            dominantState = 'focused';
            maxScore = avgStates.focused;
        }

        this._updateState(dominantState, maxScore);
    }

    _updateState(newState, confidence) {
        const previousState = this.currentState;
        this.currentState = newState;
        if (!['bored', 'distracted', 'stressed', 'anxious'].includes(newState)) {
            this.sustainedState = null;
            this.hasFiredSustained = false;
            return;
        }
        if (this.sustainedState !== newState) {
            this.sustainedState = newState;
            this.sustainedStartTime = Date.now();
            this.hasFiredSustained = false;
            return;
        }
        // The same reading for 30 seconds in a row: tell the lesson page once.
        if (!this.hasFiredSustained && Date.now() - this.sustainedStartTime >= this.sustainedThresholdMs) {
            this.hasFiredSustained = true;
            if (this.onStateChange) this.onStateChange(newState, previousState, confidence);
        }
    }

    _showStatus(kind) {
        const text = document.getElementById('emotion-camera-text');
        if (!this.statusBadge || !text) return;
        text.textContent = {
            starting: 'Starting camera…',
            on: 'Camera on. Your video stays on this device.',
            off: 'Camera off.',
            unavailable: "Camera isn't available. The lesson works without it.",
        }[kind];
        this.statusBadge.classList.toggle('is-on', kind === 'on');
        const button = document.getElementById('emotion-camera-toggle');
        if (button) {
            button.textContent = kind === 'off' ? 'Turn camera on' : 'Turn camera off';
            button.hidden = kind === 'unavailable' || kind === 'starting';
        }
    }

    toggleCamera() {
        if (this.isRunning) {
            this.stop();
            this._showStatus('off');
        } else {
            this.restart();
        }
    }

    _startLogging() {
        this.logInterval = setInterval(() => {
            if (['focused', 'bored', 'distracted', 'stressed', 'anxious'].includes(this.currentState)) {
                this._logToServer();
            }
        }, this.logFrequencyMs);
    }

    async _logToServer() {
        try {
            const payload = {
                emotion_state: this.currentState,
                confidence: this.emotionHistory.length > 0
                    ? Math.max(...Object.values(this.emotionHistory[this.emotionHistory.length - 1]))
                    : 0,
                chapter_id: this.chapterId
            };

            await fetch('/api/emotion-log', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
        } catch (error) {
            console.warn('⚠️ [EMOTION] Log failed:', error.message);
        }
    }

    stop() {
        this.isRunning = false;

        if (this.detectionInterval) {
            clearInterval(this.detectionInterval);
            this.detectionInterval = null;
        }

        if (this.logInterval) {
            clearInterval(this.logInterval);
            this.logInterval = null;
        }

        if (this.stream) {
            this.stream.getTracks().forEach(track => track.stop());
            this.stream = null;
        }

        if (this.videoElement) {
            this.videoElement.srcObject = null;
        }

        console.log('⏹️ [EMOTION] Detector stopped');
    }

    async restart() {
        try {
            this._showStatus('starting');
            await this._startCamera();
            this._startDetection();
            this._startLogging();
            this.isRunning = true;
            this._showStatus('on');
            console.log('▶️ [EMOTION] Detector restarted');
        } catch (error) {
            console.error('✗ [EMOTION] Restart failed:', error);
            this._showStatus('unavailable');
        }
    }

    getState() {
        return {
            state: this.currentState,
            history: [...this.emotionHistory],
            isRunning: this.isRunning
        };
    }

    destroy() {
        this.stop();
        if (this.containerElement) {
            this.containerElement.innerHTML = '';
        }
    }
}

window.EmotionDetector = EmotionDetector;