// Lesson page: audio with the text highlighted as it is read, optional background music,
// the key-ideas diagram, and switching between the lesson, a simpler version and a comic.

const PREFERS_LESS_MOTION = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
    || document.documentElement.classList.contains('reduce-motion');
const PLAY_ICON = '<i class="fas fa-play ml-1" aria-hidden="true"></i>';
const PAUSE_ICON = '<i class="fas fa-pause" aria-hidden="true"></i>';
const AGAIN_ICON = '<i class="fas fa-redo" aria-hidden="true"></i>';
const WAIT_ICON = '<i class="fas fa-spinner fa-spin" aria-hidden="true"></i>';

class NeuroLearnLearnManager {
    constructor() {
        this.audio = document.getElementById('audio-element');
        this.btnPlay = document.getElementById('btn-play');
        this.textContainer = document.getElementById('text-container');
        this.continuePanel = document.getElementById('continue-panel');
        
        this.sentences = [];
        this.sentenceTimes = [];
        this.activeIdx = -1;
        this.mermaidReady = false;
        this.listenedPercentage = 0;
        
        // Background music (Tone.js): off until the student turns it on
        this.ambientSynth = null;
        this.ambientLoop = null;
        this.isAmbienceStarted = false;
        this.ambienceOn = false;
        
        // Audio stream state
        this.audioReady = false;
        this.audioLoading = false;
        
        // === ADAPTIVE MODE STATE ===
        this.currentMode = 'normal'; // 'normal', 'simple', 'story'
        this.emotionDetector = null;
        this.storyRenderer = null;
        this.simpleRenderer = null;
        this.autoSwitchPausedUntil = 0;  // After "Go back", the webcam doesn't change the view for a while
        this.storyDataCache = null;     // Cache story data after first generation
        this.simpleDataCache = null;    // Cache simple data after first generation
        
        this.init();
    }

    async init() {
        try {
            if (!window.chapterData || !window.chapterData.narration_script) {
                throw new Error("Chapter data not loaded properly.");
            }
            
            this.parseScript();
            this.setupMermaid();
            this.setupEvents();
            this.setupAmbientAudio();
            
            // Load audio asynchronously
            this.loadAudio();
            
            // === INITIALIZE ADAPTIVE MODULES ===
            // The webcam only runs when a parent allowed it for this student.
            if (window.cameraAllowed) this.initEmotionDetector();
            this.initModeRenderers();
            this.setupModeEvents();
        } catch (error) {
            const panel = document.getElementById('normal-mode-content');
            if (panel) {
                panel.innerHTML = `
                    <div class="glass p-8 text-center" role="alert">
                        <p class="text-lg font-bold text-error mb-4">This lesson didn't load properly.</p>
                        <a href="/chapters" class="btn-primary px-6 py-3">Back to chapters</a>
                    </div>`;
            }
        }
    }

    // ============================
    // EMOTION DETECTION INTEGRATION
    // ============================

    initEmotionDetector() {
        this.emotionDetector = new EmotionDetector({
            chapterId: window.chapterData?.chapter_id,
            onStateChange: (newState, prevState, confidence) => {
                this.handleEmotionChange(newState, prevState, confidence);
            }
        });
        
        // Initialize with startup notification
        this.emotionDetector.init('#emotion-detector-container');
    }

    initModeRenderers() {
        // Story Mode
        this.storyRenderer = new StoryModeRenderer('#story-mode-container');
        window.storyMode = this.storyRenderer;
        
        // Simple Mode
        this.simpleRenderer = new SimpleModeRenderer('#simple-mode-container');
        window.simpleMode = this.simpleRenderer;
    }

    setupModeEvents() {
        // Listen for mode close events
        document.addEventListener('story-mode-close', () => {
            this.switchToNormal();
        });
        
        document.addEventListener('simple-mode-close', () => {
            this.switchToNormal();
        });
        
        document.addEventListener('story-mode-complete', () => {
            this.switchToNormal();
            this.revealContinue();
        });
        
        document.addEventListener('simple-mode-complete', () => {
            this.switchToNormal();
            this.revealContinue();
        });

        document.getElementById('mode-switch-back')?.addEventListener('click', () => this.goBack());
        document.getElementById('mode-switch-yes')?.addEventListener('click', () => {
            const mode = this.offeredMode;
            this.hideModeBanner();
            if (mode) this.autoSwitch(mode);
        });
    }

    // The webcam reading stayed the same for 30 seconds. Offer a different view of the lesson,
    // never more than once per pause, and never if the student is already in another view.
    handleEmotionChange(newState) {
        if (this.currentMode !== 'normal' || Date.now() < this.autoSwitchPausedUntil) return;
        const mode = (newState === 'stressed' || newState === 'anxious') ? 'story'
            : (newState === 'bored' || newState === 'distracted') ? 'simple' : null;
        if (!mode) return;
        if (window.askBeforeSwitch) {
            this.offeredMode = mode;
            this.showModeBanner(mode === 'story' ? 'Would you like to see this part as a comic?'
                : 'Would you like a simpler version of this part?', true);
        } else {
            this.autoSwitch(mode);
        }
    }

    autoSwitch(mode) {
        this.logViewEvent(mode === 'story' ? 'switched_story' : 'switched_simple');
        this.switchMode(mode);
        this.showModeBanner(mode === 'story' ? "Let's try this part as a comic." : "Here's a simpler version of this part.", false);
    }

    // "Go back" or "No": back to the lesson, and the webcam leaves the view alone for 10 minutes.
    goBack() {
        this.hideModeBanner();
        this.logViewEvent('went_back');
        this.autoSwitchPausedUntil = Date.now() + 10 * 60 * 1000;
        if (this.currentMode !== 'normal') this.switchToNormal();
    }

    logViewEvent(event) {
        if (!window.cameraAllowed) return;
        fetch('/api/emotion-log', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ emotion_state: event, chapter_id: window.chapterData?.chapter_id })
        }).catch(() => {});
    }

    async switchMode(targetMode) {
        this.hideModeBanner();
        this.updateModeIndicator(targetMode);
        if (targetMode === 'simple') await this.switchToSimple();
        else if (targetMode === 'story') await this.switchToStory();
        else this.switchToNormal();
        if (targetMode !== 'normal') this.currentMode = targetMode;
    }

    showModeBanner(message, askFirst) {
        const banner = document.getElementById('mode-switch-banner');
        if (!banner) return;
        document.getElementById('mode-switch-title').textContent = message;
        document.getElementById('mode-switch-yes').hidden = !askFirst;
        document.getElementById('mode-switch-back').textContent = askFirst ? 'No, keep reading' : 'Go back to the lesson';
        banner.classList.remove('hidden');
    }

    hideModeBanner() {
        document.getElementById('mode-switch-banner')?.classList.add('hidden');
        this.offeredMode = null;
    }

    updateModeIndicator(mode) {
        const indicator = document.getElementById('mode-indicator');
        const label = document.getElementById('mode-label');
        if (!indicator || !label) return;
        indicator.className = 'mode-indicator' + (mode === 'story' ? ' story-active' : mode === 'simple' ? ' simple-active' : '');
        label.textContent = mode === 'story' ? 'Comic' : mode === 'simple' ? 'Simpler version' : 'Lesson';
    }

    async switchToSimple() {
        // Hide normal content
        const normalContent = document.getElementById('normal-mode-content');
        if (normalContent) normalContent.classList.add('hidden');
        
        // Hide story if visible
        this.storyRenderer.hide();
        
        // Pause audio
        if (this.audio && !this.audio.paused) this.audio.pause();
        
        // Check cache
        if (this.simpleDataCache) {
            this.simpleRenderer.render(this.simpleDataCache);
            return;
        }
        
        // Show loading
        this.simpleRenderer.showLoading();
        
        // Fetch simplified content
        try {
            const response = await fetch('/api/generate-simple', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ chapter_id: window.chapterData?.chapter_id })
            });
            
            const data = await response.json().catch(() => ({}));
            if (!response.ok || data.error) {
                this.switchToNormal();
                this.showAudioStatus(data.error || "The simpler version isn't ready right now. Let's keep going with the lesson.");
                return;
            }
            this.simpleDataCache = data;
            this.simpleRenderer.render(data);
        } catch (error) {
            this.switchToNormal();
            this.showAudioStatus("The simpler version isn't ready right now. Let's keep going with the lesson.");
        }
    }

    async switchToStory() {
        // Hide normal content
        const normalContent = document.getElementById('normal-mode-content');
        if (normalContent) normalContent.classList.add('hidden');
        
        // Hide simple if visible
        this.simpleRenderer.hide();
        
        // Pause audio
        if (this.audio && !this.audio.paused) this.audio.pause();
        
        // Check cache
        if (this.storyDataCache) {
            this.storyRenderer.render(this.storyDataCache);
            return;
        }
        
        // Show loading
        this.storyRenderer.showLoading();
        
        try {
            const response = await fetch('/api/generate-story', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ chapter_id: window.chapterData?.chapter_id })
            });
            const data = await response.json().catch(() => ({}));
            if (!response.ok || data.error) {
                this.switchToNormal();
                this.showAudioStatus(data.error || "The comic isn't ready right now. Let's keep going with the lesson.");
                return;
            }
            this.storyDataCache = data;
            this.storyRenderer.render(data);
            this.storyRenderer.loadPictures(window.chapterData?.chapter_id, data.pictures === 'on');
        } catch (error) {
            this.switchToNormal();
            this.showAudioStatus("The comic isn't ready right now. Let's keep going with the lesson.");
        }
    }

    switchToNormal() {
        this.storyRenderer.stopPictures();
        
        // Show normal content
        const normalContent = document.getElementById('normal-mode-content');
        if (normalContent) normalContent.classList.remove('hidden');
        
        // Hide other modes
        this.storyRenderer.hide();
        this.simpleRenderer.hide();
        
        this.currentMode = 'normal';
        this.updateModeIndicator('normal');
    }

    // =====================
    // AUDIO & PLAYBACK
    // =====================

    setupAudioEvents() {
        this.audio.onloadedmetadata = () => {
            const hasValidDuration = this.audio.duration && !isNaN(this.audio.duration) && this.audio.duration !== Infinity;
            this.audioReady = true;
            this.audioLoading = false;
            
            if (hasValidDuration && this.sentences.length > 0) {
                const perSent = this.audio.duration / this.sentences.length;
                this.sentenceTimes = this.sentences.map((_, i) => i * perSent);
                document.getElementById('time-display').innerText = `0:00 / ${this.formatTime(this.audio.duration)}`;
            }
            
            this.setPlayButton('play');
            this.hideAudioStatus();
        };

        this.audio.oncanplaythrough = () => {
            if (!this.audioReady) {
                this.audioReady = true;
                this.audioLoading = false;
                this.setPlayButton('play');
                this.hideAudioStatus();
            }
        };

        this.audio.onerror = () => {
            this.showAudioStatus("The audio didn't load. You can read the lesson text instead.", true);
            this.setPlayButton('play');
            this.audioLoading = false;
        };
    }

    loadAudio(forceVoice = null) {
        const chapterId = window.chapterData?.chapter_id;
        if (!chapterId) {
            this.showAudioStatus("There's no audio for this lesson. You can read the text instead.", true);
            return;
        }

        const voice = forceVoice || window.userVoice || 'standard_female';
        
        this.audioLoading = true;
        this.audioReady = false;
        this.showAudioStatus("Getting the audio ready…");
        this.setPlayButton('wait');

        const audioUrl = `/api/audio/stream/${chapterId}?voice=${voice}&_t=${Date.now()}`;
        this.audio.src = audioUrl;
        this.audio.load();
        this.setupAudioEvents();
    }

    setPlayButton(state) {
        const looks = {
            play: [PLAY_ICON, 'Play the lesson'], pause: [PAUSE_ICON, 'Pause the lesson'],
            again: [AGAIN_ICON, 'Play the lesson again'], wait: [WAIT_ICON, 'Getting the audio ready'],
        };
        const [icon, label] = looks[state];
        this.btnPlay.innerHTML = icon;
        this.btnPlay.setAttribute('aria-label', label);
        this.btnPlay.disabled = state === 'wait';
    }

    // Short messages under the play button. Problems stay until the next message; others fade after a few seconds.
    showAudioStatus(message, isProblem = false) {
        const el = document.getElementById('audio-status');
        if (!el) return;
        clearTimeout(this.statusTimer);
        el.textContent = message;
        el.className = `mb-4 rounded-lg px-3 py-2 ${isProblem ? 'bg-reward-soft' : 'bg-info-soft'}`;
        if (!isProblem) this.statusTimer = setTimeout(() => this.hideAudioStatus(), 6000);
    }

    hideAudioStatus() {
        document.getElementById('audio-status')?.classList.add('hidden');
    }

    parseScript() {
        const fullScript = window.chapterData?.narration_script || "No narration provided.";
        
        const sentenceArr = fullScript.match(/[^.!?]+[.!?]+/g) || [fullScript];
        
        this.textContainer.innerHTML = '';
        this.sentences = [];
        
        sentenceArr.forEach((s, i) => {
            const div = document.createElement('div');
            div.className = 'sentence upcoming';
            div.id = `sent-${i}`;
            div.innerText = s.trim();
            div.onclick = () => this.jumpTo(i);
            this.textContainer.appendChild(div);
            this.sentences.push(div);
        });
            
        const estimatedDuration = this.sentences.length * 5;
        const perSent = estimatedDuration / (this.sentences.length || 1);
        this.sentenceTimes = this.sentences.map((_, i) => i * perSent);
        document.getElementById('time-display').innerText = `0:00 / ~${this.formatTime(estimatedDuration)}`;
    }

    jumpTo(idx) {
        if (!this.audioReady) return;
        this.audio.currentTime = this.sentenceTimes[idx];
        if (this.audio.paused) this.togglePlay();
    }

    setupEvents() {
        this.btnPlay.onclick = () => this.togglePlay();
        
        this.audio.ontimeupdate = () => {
            const cur = this.audio.currentTime;
            this.updateTextSync(cur);
            this.updateProgressBar(cur);
            
            const hasValidDuration = this.audio.duration && !isNaN(this.audio.duration) && this.audio.duration !== Infinity;
            
            if (hasValidDuration) {
                this.listenedPercentage = Math.round((cur / this.audio.duration) * 100);
            } else {
                const estDur = this.sentences.length * 5;
                this.listenedPercentage = Math.round((cur / estDur) * 100);
            }
            
            if (this.listenedPercentage >= 80) {
                this.revealContinue();
            }
        };

        this.audio.onplay = () => {
            this.setPlayButton('pause');
            if (this.ambienceOn) this.startAmbience();
        };
        this.audio.onpause = () => {
            if (!this.audio.ended) this.setPlayButton('play');
            this.stopAmbience();
        };

        this.audio.onended = () => {
            this.setPlayButton('again');
            this.listenedPercentage = 100;
            this.revealContinue();
        };

        document.getElementById('toggle-read').onclick = () => {
            this.audio.pause();
            this.stopAmbience();
            this.listenedPercentage = 100;
            this.revealContinue();
            
            this.sentences.forEach(s => {
                s.classList.remove('active', 'upcoming');
                s.classList.add('past');
            });
            this.textContainer.scrollTop = this.textContainer.scrollHeight;
        };

        const ambienceToggle = document.getElementById('ambience-toggle');
        const volumeRow = document.getElementById('ambience-volume-row');
        const volSlider = document.getElementById('ambience-vol');
        if (!this.ambientSynth) {
            ambienceToggle.closest('div').hidden = true;  // music library didn't load
        }
        ambienceToggle.onclick = () => {
            this.ambienceOn = !this.ambienceOn;
            ambienceToggle.setAttribute('aria-checked', String(this.ambienceOn));
            volumeRow.hidden = !this.ambienceOn;
            if (this.ambienceOn && !this.audio.paused) this.startAmbience();
            if (!this.ambienceOn) this.stopAmbience();
        };
        volSlider.oninput = (e) => {
            try { Tone.getDestination().volume.value = Number(e.target.value); } catch (err) { /* music unavailable */ }
        };
    }

    togglePlay() {
        if (!this.audioReady) return;
        
        if (this.audio.paused) {
            this.audio.play().catch(() => {
                this.showAudioStatus("The browser stopped the audio from playing. Press play again.", true);
            });
        } else {
            this.audio.pause();
        }
    }

    updateTextSync(time) {
        if (!this.sentences || this.sentences.length === 0) return;
        
        let newIdx = 0;
        for (let i = 0; i < this.sentenceTimes.length; i++) {
            if (time >= this.sentenceTimes[i]) newIdx = i;
            else break;
        }

        if (newIdx !== this.activeIdx) {
            this.activeIdx = newIdx;
            this.sentences.forEach((s, i) => {
                s.classList.remove('active', 'past', 'upcoming');
                if (i < newIdx) s.classList.add('past');
                else if (i === newIdx) {
                    s.classList.add('active');
                    s.scrollIntoView({ behavior: PREFERS_LESS_MOTION() ? 'auto' : 'smooth', block: 'nearest' });
                }
                else s.classList.add('upcoming');
            });
        }
    }

    updateProgressBar(time) {
        const hasValidDuration = this.audio.duration && !isNaN(this.audio.duration) && this.audio.duration !== Infinity;
        
        if (!hasValidDuration) {
            const estDur = this.sentences.length * 5;
            document.getElementById('time-display').innerText = `${this.formatTime(Math.max(0, time))} / ~${this.formatTime(estDur)}`;
            
            const percent = Math.min((time / estDur) * 100, 100);
            document.getElementById('playback-progress').style.width = `${percent}%`;
        } else {
            const percent = Math.min((time / this.audio.duration) * 100, 100);
            document.getElementById('playback-progress').style.width = `${percent}%`;
            document.getElementById('time-display').innerText = `${this.formatTime(time)} / ${this.formatTime(this.audio.duration)}`;
        }
    }

    revealContinue() {
        const panel = this.continuePanel;
        panel.classList.remove('hidden');
        requestAnimationFrame(() => panel.classList.remove('opacity-0'));
    }

    setupMermaid() {
        const container = document.getElementById('mermaid-container');
        const code = window.chapterData?.visualization?.mermaid_code;
        const unavailable = () => {
            container.innerHTML = '<p class="text-ink-2 text-center py-6">No diagram for this chapter.</p>';
        };
        if (!code || typeof mermaid === 'undefined') { unavailable(); return; }

        const css = getComputedStyle(document.documentElement);
        const v = (name) => css.getPropertyValue(name).trim();
        mermaid.initialize({
            startOnLoad: false,
            theme: 'base',
            securityLevel: 'strict',
            logLevel: 'fatal',
            fontFamily: v('--font-ui'),
            themeVariables: {
                background: v('--surface-2'),
                primaryColor: v('--primary-soft'),
                primaryTextColor: v('--ink'),
                primaryBorderColor: v('--primary'),
                lineColor: v('--ink-2'),
                textColor: v('--ink'),
                fontSize: '16px',
            }
        });
        mermaid.render('diagram-svg', code)
            .then(({ svg }) => {
                container.innerHTML = svg;
                container.querySelector('svg')?.setAttribute('aria-label', 'Diagram of the key ideas in this chapter');
                this.mermaidReady = true;
            })
            .catch(unavailable);
    }

    setupAmbientAudio() {
        try {
            const style = window.cognitiveStyle;
            
            if (style === 'focus') {
                this.ambientSynth = new Tone.PolySynth(Tone.Synth).toDestination();
                this.ambientSynth.set({ 
                    oscillator: { type: 'sine' },
                    envelope: { attack: 2, release: 2 } 
                });
            } else {
                this.ambientSynth = new Tone.MembraneSynth().toDestination();
            }
            
            Tone.getDestination().volume.value = -28;
        } catch (e) {
            this.ambientSynth = null;  // no music; the lesson works without it
        }
    }

    async startAmbience() {
        try {
            if (!this.isAmbienceStarted) {
                await Tone.start();
                this.isAmbienceStarted = true;
            }
            
            // Made once: making a new loop on every play stacked the music up
            if (!this.ambientLoop) {
                this.ambientLoop = window.cognitiveStyle === 'focus'
                    ? new Tone.Loop(time => this.ambientSynth.triggerAttackRelease(["C3", "E3", "G3", "B3"], "4n", time), "2n").start(0)
                    : new Tone.Loop(time => this.ambientSynth.triggerAttackRelease("C1", "8n", time), "4n").start(0);
            }
            Tone.Transport.start();
        } catch (e) {
            /* music unavailable; the lesson carries on */
        }
    }

    stopAmbience() {
        try { Tone.Transport.pause(); } catch (e) { /* music unavailable */ }
    }

    formatTime(seconds) {
        if (!seconds || isNaN(seconds)) return "0:00";
        const m = Math.floor(seconds / 60);
        const s = Math.floor(seconds % 60);
        return `${m}:${s < 10 ? '0' : ''}${s}`;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.manager = new NeuroLearnLearnManager();
});
