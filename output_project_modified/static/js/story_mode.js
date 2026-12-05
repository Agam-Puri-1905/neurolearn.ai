/**
 * NeuroLearn AI — Story Mode Renderer
 * Renders manga-style asymmetric bento-grid comic panels
 * The story text shows at once; AI pictures fill in as the server finishes drawing them.
 * All AI text is escaped before it goes into the page.
 */

function escapeStoryText(value) {
    const div = document.createElement('div');
    div.textContent = value == null ? '' : String(value);
    return div.innerHTML;
}

class StoryModeRenderer {
    constructor(containerSelector) {
        this.container = document.querySelector(containerSelector);
        this.panels = [];
        this.storyTitle = '';
        this.readAloudScript = '';
        this.currentPanel = 0;
        this.isLoading = false;
        this.isReading = false;
        this.speechSynth = window.speechSynthesis;
        this.pictureTimer = null;
    }

    /**
     * Show loading state while story generates
     */
    showLoading() {
        if (!this.container) return;
        this.isLoading = true;
        
        this.container.innerHTML = `
            <div class="story-loading">
                <div class="story-loading-spinner">
                    <div class="story-loading-ring"></div>
                    <div class="story-loading-icon">📖</div>
                </div>
                <h3 class="story-loading-title">Crafting Your Story...</h3>
                <p class="story-loading-sub">Our AI sensei is drawing a manga adventure just for you!</p>
                <div class="story-loading-steps">
                    <div class="story-loading-step active" id="story-step-1">
                        <i class="fas fa-pen-fancy"></i> Writing story panels...
                    </div>
                    <div class="story-loading-step" id="story-step-2">
                        <i class="fas fa-paint-brush"></i> Generating manga art...
                    </div>
                    <div class="story-loading-step" id="story-step-3">
                        <i class="fas fa-magic"></i> Assembling comic...
                    </div>
                </div>
            </div>
        `;
        this.container.classList.remove('hidden');
    }

    /**
     * Update loading step progress
     */
    updateLoadingStep(step) {
        for (let i = 1; i <= 3; i++) {
            const el = document.getElementById(`story-step-${i}`);
            if (el) {
                el.classList.toggle('active', i === step);
                el.classList.toggle('done', i < step);
            }
        }
    }

    /**
     * Render the manga story with panels
     */
    render(storyData) {
        if (!this.container || !storyData) return;
        
        this.storyTitle = storyData.story_title || 'Learning Adventure';
        this.panels = storyData.panels || [];
        this.readAloudScript = storyData.read_aloud_script || '';
        this.isLoading = false;
        
        const panelsHTML = this.panels.map((panel, idx) => {
            const sizeClass = `manga-panel-${escapeStoryText(panel.panel_size || 'medium')}`;
            return `
                <div class="manga-panel ${sizeClass}" data-panel="${idx}">
                    <div class="manga-panel-inner">
                        <div class="manga-panel-placeholder" id="manga-picture-${idx}">
                            <div class="manga-placeholder-icon" aria-hidden="true">🎨</div>
                            <span class="manga-picture-note">Picture on its way</span>
                        </div>
                        <div class="manga-panel-overlay">
                            <div class="manga-panel-number">${idx + 1}</div>
                            ${panel.sfx ? `<div class="manga-sfx">${escapeStoryText(panel.sfx)}</div>` : ''}
                            <div class="manga-speech-bubble">
                                <p class="manga-dialogue">${escapeStoryText(panel.dialogue)}</p>
                            </div>
                            ${panel.concept_taught ? `<div class="manga-concept-tag"><i class="fas fa-lightbulb" aria-hidden="true"></i> ${escapeStoryText(panel.concept_taught)}</div>` : ''}
                        </div>
                        <button type="button" class="manga-panel-read-btn" onclick="storyMode.readPanel(${idx})" aria-label="Read panel ${idx + 1} aloud">
                            <i class="fas fa-volume-up" aria-hidden="true"></i>
                        </button>
                    </div>
                </div>
            `;
        }).join('');

        this.container.innerHTML = `
            <div class="story-mode-wrapper">
                <div class="story-mode-header">
                    <div class="story-mode-title-row">
                        <h2 class="story-mode-title">
                            <span class="story-mode-badge">📖 STORY MODE</span>
                            ${escapeStoryText(this.storyTitle)}
                        </h2>
                        <div class="story-mode-controls">
                            <button class="story-control-btn" onclick="storyMode.readAll()" id="story-read-all-btn" title="Read entire story aloud">
                                <i class="fas fa-play"></i> Read Aloud
                            </button>
                            <button type="button" class="story-control-btn story-control-close" onclick="storyMode.close()" aria-label="Back to the lesson">
                                <i class="fas fa-times" aria-hidden="true"></i>
                            </button>
                        </div>
                    </div>
                    <p class="story-mode-subtitle">The same lesson, told as a comic.</p>
                </div>
                
                <div class="manga-grid">
                    ${panelsHTML}
                </div>
                
                <div class="story-mode-footer">
                    <button class="btn-primary story-continue-btn" onclick="storyMode.complete()">
                        I've Read the Story! Continue <i class="fas fa-arrow-right ml-2"></i>
                    </button>
                </div>
            </div>
        `;

        this.container.classList.remove('hidden');
        
        document.querySelectorAll('.manga-panel').forEach(p => p.classList.add('manga-panel-visible'));
    }

    /**
     * Ask the server for finished pictures every few seconds, for up to 4 minutes.
     */
    loadPictures(chapterId, picturesOn) {
        this.stopPictures();
        if (!picturesOn) {
            this.container.querySelectorAll('.manga-picture-note').forEach(n => { n.textContent = ''; });
            return;
        }
        const shown = new Set();
        const started = Date.now();
        const check = async () => {
            try {
                const response = await fetch(`/api/story-pictures/${chapterId}?have=${[...shown].join(',')}`);
                if (!response.ok) return this.finishPictures(shown);
                const data = await response.json();
                for (const [index, picture] of Object.entries(data.pictures || {})) {
                    this.showPicture(Number(index), picture);
                    shown.add(Number(index));
                }
                if (data.done || Date.now() - started > 4 * 60 * 1000) return this.finishPictures(shown);
            } catch (error) {
                return this.finishPictures(shown);
            }
            this.pictureTimer = setTimeout(check, 4000);
        };
        check();
    }

    showPicture(index, picture) {
        const slot = document.getElementById(`manga-picture-${index}`);
        if (!slot || !/^[A-Za-z0-9+/=]+$/.test(picture)) return;
        const img = document.createElement('img');
        img.src = `data:image/png;base64,${picture}`;
        img.alt = '';  // decorative: the panel's words carry the lesson
        img.className = 'manga-panel-image';
        slot.replaceWith(img);
    }

    finishPictures(shown) {
        this.stopPictures();
        this.container.querySelectorAll('.manga-picture-note').forEach(n => { n.textContent = ''; });
    }

    stopPictures() {
        if (this.pictureTimer) clearTimeout(this.pictureTimer);
        this.pictureTimer = null;
    }

    /**
     * Read a single panel aloud using browser TTS
     */
    readPanel(panelIndex) {
        if (this.isReading) {
            this.speechSynth.cancel();
            this.isReading = false;
            return;
        }
        
        const panel = this.panels[panelIndex];
        if (!panel || !panel.dialogue) return;
        
        const utterance = new SpeechSynthesisUtterance(panel.dialogue);
        utterance.rate = 0.9;
        utterance.pitch = 1.1;
        utterance.lang = 'en-US';
        
        // Highlight current panel
        document.querySelectorAll('.manga-panel').forEach(p => p.classList.remove('manga-panel-reading'));
        const panelEl = document.querySelector(`[data-panel="${panelIndex}"]`);
        if (panelEl) panelEl.classList.add('manga-panel-reading');
        
        utterance.onend = () => {
            this.isReading = false;
            if (panelEl) panelEl.classList.remove('manga-panel-reading');
        };
        
        this.isReading = true;
        this.speechSynth.speak(utterance);
    }

    /**
     * Read the entire story aloud
     */
    readAll() {
        if (this.isReading) {
            this.speechSynth.cancel();
            this.isReading = false;
            const btn = document.getElementById('story-read-all-btn');
            if (btn) btn.innerHTML = '<i class="fas fa-play"></i> Read Aloud';
            return;
        }
        
        const text = this.readAloudScript || this.panels.map(p => p.dialogue).join('. ');
        if (!text) return;
        
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 0.85;
        utterance.pitch = 1.05;
        utterance.lang = 'en-US';
        
        const btn = document.getElementById('story-read-all-btn');
        if (btn) btn.innerHTML = '<i class="fas fa-stop"></i> Stop Reading';
        
        // Animate through panels as reading progresses
        let panelIdx = 0;
        const wordsPerPanel = text.split(' ').length / this.panels.length;
        const timePerPanel = (text.split(' ').length / 2.5) / this.panels.length * 1000; // ~2.5 words/sec
        
        const panelHighlighter = setInterval(() => {
            if (!this.isReading || panelIdx >= this.panels.length) {
                clearInterval(panelHighlighter);
                return;
            }
            document.querySelectorAll('.manga-panel').forEach(p => p.classList.remove('manga-panel-reading'));
            const el = document.querySelector(`[data-panel="${panelIdx}"]`);
            if (el) {
                el.classList.add('manga-panel-reading');
                const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                el.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' });
            }
            panelIdx++;
        }, timePerPanel);
        
        utterance.onend = () => {
            this.isReading = false;
            clearInterval(panelHighlighter);
            document.querySelectorAll('.manga-panel').forEach(p => p.classList.remove('manga-panel-reading'));
            if (btn) btn.innerHTML = '<i class="fas fa-play"></i> Read Aloud';
        };
        
        this.isReading = true;
        this.speechSynth.speak(utterance);
    }

    /**
     * Close story mode, return to normal
     */
    close() {
        this.stopPictures();
        if (this.isReading) {
            this.speechSynth.cancel();
            this.isReading = false;
        }
        
        this.container.classList.add('hidden');
        
        // Dispatch event for learn.js to handle
        document.dispatchEvent(new CustomEvent('story-mode-close'));
    }

    /**
     * Mark story as complete
     */
    complete() {
        this.close();
        document.dispatchEvent(new CustomEvent('story-mode-complete'));
    }

    /**
     * Hide the container
     */
    hide() {
        if (this.container) this.container.classList.add('hidden');
    }

    /**
     * Show the container
     */
    show() {
        if (this.container) this.container.classList.remove('hidden');
    }
}

// Global instance
window.storyMode = null;
