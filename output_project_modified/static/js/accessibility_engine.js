/**
 * AccessibilityEngine: adapts every page to the student's learning profile (window.NEURO_PROFILE).
 * Colours come from the Calm Paper palette variables, so light, dark and high contrast all work.
 */
class AccessibilityEngine {
    constructor(profile) {
        this.profile = profile || {};
        this.root = document.documentElement;
        this.body = document.body;
    }

    init() {
        this.applyDyslexiaMode();
        this.applyReducedMotion();
        this.applyLowStimulationMode();
        this.applyTextSize();
        this.applyColorOverlay();
        this.applyVoiceFirstMode();
        this.applyAnxietyMode();
        this.setupKeyboardShortcuts();
    }

    addStyle(id, css) {
        const style = document.createElement('style');
        style.id = id;
        style.textContent = css;
        document.head.appendChild(style);
    }

    applyDyslexiaMode() {
        if (!this.profile.has_dyslexia) return;
        // Atkinson Hyperlegible (the site font) was designed to keep similar letters apart;
        // extra letter, word and line spacing is what helps most here.
        let css = `
            body, p, li, td, label, input, select, textarea { letter-spacing: 0.05em; word-spacing: 0.16em; }
            p, li, .sentence { line-height: 1.9 !important; text-align: left !important; }
            em { font-style: normal !important; font-weight: 700 !important; }
        `;
        if (this.profile.dyslexia_tracking) {
            css += `
                p { max-width: 65ch; }
                .sentence { border-bottom: 1px dashed var(--border); }
            `;
        }
        this.addStyle('dyslexia-styles', css);
        this.body.setAttribute('data-dyslexia', 'true');
    }

    applyReducedMotion() {
        if (this.profile.sensory_visual || this.profile.sensory_sensitive || this.profile.autism_predictability) {
            this.root.classList.add('reduce-motion');
        }
    }

    applyLowStimulationMode() {
        if (!(this.profile.sensory_clutter || this.profile.sensory_visual || this.profile.autism_predictability)) return;
        // Flatter, quieter screens: no shadows, no decorative images.
        this.addStyle('low-stim-styles', `
            .glass, [class*="shadow"] { box-shadow: none !important; }
            .decorative { display: none !important; }
        `);
        this.body.setAttribute('data-low-stim', 'true');
    }

    applyTextSize() {
        // Students who read more slowly start with larger text, unless they picked a size themselves.
        const settings = JSON.parse(localStorage.getItem('neurolearn_accessibility') || '{}');
        if (this.profile.slow_processing && !settings.text_size) this.root.style.fontSize = '112.5%';
    }

    applyColorOverlay() {
        if (!this.profile.irlen_syndrome) return;

        const overlay = document.createElement('div');
        overlay.id = 'irlen-overlay';
        overlay.setAttribute('aria-hidden', 'true');
        overlay.className = 'irlen-overlay';
        document.body.appendChild(overlay);

        const button = document.createElement('button');
        button.type = 'button';
        button.id = 'overlay-toggle';
        button.className = 'btn-secondary irlen-toggle';
        button.textContent = 'Tinted overlay';
        button.setAttribute('aria-pressed', 'true');
        button.addEventListener('click', () => {
            const on = overlay.hidden;
            overlay.hidden = !on;
            button.setAttribute('aria-pressed', String(on));
        });
        document.body.appendChild(button);
    }

    applyVoiceFirstMode() {
        if (!this.profile.voice_first_input) return;
        const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!Recognition) return;

        document.querySelectorAll('textarea, input[type="text"]').forEach(input => {
            if (input.closest('.pf-wizard') || input.nextElementSibling?.classList.contains('voice-btn')) return;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'btn-secondary voice-btn';
            button.setAttribute('aria-label', 'Speak instead of typing');
            button.innerHTML = '<i class="fas fa-microphone" aria-hidden="true"></i>';
            input.parentNode.insertBefore(button, input.nextSibling);
            button.addEventListener('click', () => this._startSpeechRecognition(Recognition, input));
        });
    }

    applyAnxietyMode() {
        if (!this.profile.has_anxiety) return;

        if (this.profile.hide_leaderboard) {
            document.querySelectorAll('[id*="leaderboard"], [class*="leaderboard"], [class*="rank"]').forEach(el => {
                el.style.display = 'none';
            });
        }
        document.querySelectorAll('[id*="timer"], [class*="timer"], [class*="countdown"]').forEach(el => {
            el.style.display = 'none';
        });
        // A wrong answer is shown in calm blue rather than red. The words still say which answer it was.
        this.addStyle('anxiety-styles', `
            .quiz-option.is-wrong { border-color: var(--info); background: var(--info-soft); }
            .quiz-option.is-wrong .ml-auto { color: var(--info); }
        `);
    }

    setupKeyboardShortcuts() {
        document.addEventListener('keydown', (e) => {
            // Alt+R: play or pause the lesson audio
            if (e.altKey && e.key === 'r') {
                const audioEl = document.querySelector('audio');
                if (audioEl) { e.preventDefault(); audioEl.paused ? audioEl.play() : audioEl.pause(); }
            }
            // Alt+B: take a break
            if (e.altKey && e.key === 'b') {
                const breakBtn = document.querySelector('#break-btn, [data-action="break"]');
                if (breakBtn) { e.preventDefault(); breakBtn.click(); }
            }
        });
    }

    _startSpeechRecognition(Recognition, targetInput) {
        const recognition = new Recognition();
        recognition.lang = 'en-IN';
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.onresult = (event) => {
            targetInput.value = event.results[0][0].transcript;
            targetInput.dispatchEvent(new Event('input', { bubbles: true }));
        };
        recognition.start();
    }
}
