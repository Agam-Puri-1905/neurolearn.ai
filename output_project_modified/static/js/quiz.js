// Quiz page: shows one question at a time and sends the student's answers to the server,
// which does the marking. Question text comes from the AI or a reviewer, so it is always
// added as plain text, never as HTML.

const DIFFICULTY_LABELS = { easy: 'Easy', medium: 'Medium', hard: 'Hard' };
const DIFFICULTY_SECONDS = { easy: 30, medium: 20, hard: 15 };

class NeuroLearnQuizManager {
    constructor() {
        this.chapterId = window.chapterId;
        this.questions = [];
        this.currIdx = 0;
        this.score = 0;
        this.answers = [];
        this.timer = 30;
        this.timerRemaining = 30;
        this.timerInterval = null;

        this.optionsContainer = document.getElementById('options-container');
        this.btnNext = document.getElementById('btn-next');

        this.init();
    }

    async init() {
        try {
            const resp = await fetch(`/api/quiz-data/${this.chapterId}`);
            const data = await resp.json();
            if (!resp.ok || !Array.isArray(data.questions) || data.questions.length === 0) {
                this.showError(data.error || "This quiz isn't ready yet.");
                return;
            }
            this.questions = data.questions.map((q, idx) => ({
                question: q.question || `Question ${idx + 1}`,
                options: Array.isArray(q.options) ? q.options : [],
                correct: Number.isInteger(q.correct) ? q.correct : -1,
                explanation: q.explanation || '',
                difficulty: String(q.difficulty || 'medium').toLowerCase(),
                concept_tag: q.concept_tag || '',
            }));
            this.setupEvents();
            this.renderQuestion();
        } catch (e) {
            this.showError("We couldn't load the quiz. Check your internet connection and try again.");
        }
    }

    showError(message) {
        const card = document.getElementById('quiz-card');
        card.innerHTML = `
            <div class="text-center py-8" role="alert">
                <p class="text-lg font-bold text-error mb-3"></p>
                <a href="/chapters" class="btn-primary px-6 py-3">Back to chapters</a>
            </div>`;
        card.querySelector('p').textContent = message;
    }

    setupEvents() {
        this.btnNext.onclick = () => this.nextQuestion();

        const toggle = document.getElementById('toggle-ref');
        toggle.onclick = () => {
            const panel = document.getElementById('ref-panel');
            const open = panel.classList.toggle('hidden') === false;
            toggle.setAttribute('aria-expanded', String(open));
        };

        const btnVoice = document.getElementById('btn-voice');
        const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!Recognition) {
            btnVoice.hidden = true;
            return;
        }
        const recognition = new Recognition();
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.lang = 'en-IN';
        btnVoice.onclick = () => {
            recognition.start();
            btnVoice.setAttribute('aria-pressed', 'true');
        };
        recognition.onend = () => btnVoice.setAttribute('aria-pressed', 'false');
        recognition.onresult = (e) => this.handleVoiceCommand(e.results[0][0].transcript.toLowerCase());
    }

    handleVoiceCommand(text) {
        const btns = this.optionsContainer.querySelectorAll('button');
        if (btns.length === 0) return;

        let targetIndex = -1;
        if (/\b(a|one|1|first)\b/i.test(text)) targetIndex = 0;
        else if (/\b(b|two|2|second|to|too)\b/i.test(text)) targetIndex = 1;
        else if (/\b(c|three|3|third|see)\b/i.test(text)) targetIndex = 2;
        else if (/\b(d|four|4|fourth|for)\b/i.test(text)) targetIndex = 3;

        if (targetIndex === -1) {
            btns.forEach((btn, idx) => {
                const answer = (btn.dataset.answer || '').toLowerCase();
                if (answer.length > 3 && (text.includes(answer) || answer.includes(text))) targetIndex = idx;
            });
        }

        if (targetIndex >= 0 && targetIndex < btns.length && !btns[targetIndex].disabled) {
            btns[targetIndex].click();
        } else {
            this.showExplanation(`We didn't catch that. Try saying "A", "B", "C" or "D".`);
        }
    }

    renderQuestion() {
        if (this.currIdx >= this.questions.length) {
            this.finishQuiz();
            return;
        }
        const q = this.questions[this.currIdx];

        document.getElementById('current-q').textContent = this.currIdx + 1;
        document.getElementById('total-q').textContent = this.questions.length;
        document.getElementById('quiz-progress').style.width = `${(this.currIdx / this.questions.length) * 100}%`;
        document.getElementById('concept-tag').textContent = q.concept_tag;
        document.getElementById('question-text').textContent = q.question;
        document.getElementById('difficulty-badge').textContent = DIFFICULTY_LABELS[q.difficulty] || 'Medium';

        this.optionsContainer.innerHTML = '';
        q.options.forEach((opt, i) => {
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'quiz-option';
            btn.dataset.answer = String(opt);

            const letter = document.createElement('span');
            letter.className = 'quiz-option-letter';
            letter.setAttribute('aria-hidden', 'true');
            letter.textContent = String.fromCharCode(65 + i);

            const label = document.createElement('span');
            label.textContent = String(opt);

            btn.append(letter, label);
            btn.onclick = () => this.selectOption(i);
            this.optionsContainer.appendChild(btn);
        });

        document.getElementById('explanation-panel').classList.add('hidden');
        this.btnNext.disabled = true;
        const first = this.optionsContainer.querySelector('button');
        if (first && this.currIdx > 0) first.focus();

        this.startTimer(q.difficulty);
    }

    startTimer(diff) {
        if (this.timerInterval) clearInterval(this.timerInterval);
        if (!window.quizTimed) return; // no time limit for students with learning needs

        this.timer = DIFFICULTY_SECONDS[diff] || 20;
        this.timerRemaining = this.timer;
        this.updateTimerUI();

        this.timerInterval = setInterval(() => {
            this.timerRemaining--;
            if (this.timerRemaining <= 0) {
                this.timerRemaining = 0;
                clearInterval(this.timerInterval);
                this.selectOption(-1); // time ran out
            }
            this.updateTimerUI();
        }, 1000);
    }

    updateTimerUI() {
        const stroke = document.getElementById('timer-stroke');
        if (!stroke) return;
        stroke.style.strokeDashoffset = 125.6 * (1 - (this.timerRemaining / this.timer));
        document.getElementById('timer-text').textContent = `${this.timerRemaining}s`;
    }

    showExplanation(text) {
        document.getElementById('explanation-text').textContent = text;
        document.getElementById('explanation-panel').classList.remove('hidden');
    }

    selectOption(idx) {
        clearInterval(this.timerInterval);
        const q = this.questions[this.currIdx];
        this.answers[this.currIdx] = idx;

        this.optionsContainer.querySelectorAll('button').forEach((btn, i) => {
            btn.disabled = true;
            const mark = document.createElement('span');
            mark.className = 'ml-auto font-semibold';
            if (i === q.correct) {
                btn.classList.add('is-correct');
                mark.innerHTML = '<i class="fas fa-check-circle mr-1" aria-hidden="true"></i>Right answer';
                btn.appendChild(mark);
            } else if (i === idx) {
                btn.classList.add('is-wrong');
                mark.innerHTML = '<i class="fas fa-times-circle mr-1" aria-hidden="true"></i>Your answer';
                btn.appendChild(mark);
            }
        });

        if (idx === q.correct) {
            this.score++;
            document.getElementById('running-score').textContent = this.score;
        }

        const lead = idx === q.correct ? 'Well done. ' : (idx === -1 ? "Time's up. " : 'Not quite. ');
        this.showExplanation(lead + q.explanation);
        this.btnNext.disabled = false;
        this.btnNext.focus();
    }

    nextQuestion() {
        this.currIdx++;
        this.renderQuestion();
    }

    async finishQuiz() {
        this.btnNext.disabled = true;
        document.getElementById('quiz-progress').style.width = '100%';
        try {
            const resp = await fetch('/api/submit-quiz', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ chapter_id: this.chapterId, answers: this.answers })
            });
            const result = await resp.json();
            if (resp.ok && result.redirect) {
                window.location.href = result.redirect;
                return;
            }
            this.showRetry(result.error || "We couldn't save your answers.");
        } catch (e) {
            this.showRetry("We couldn't reach NeuroLearn to save your answers.");
        }
    }

    showRetry(message) {
        this.showExplanation(`${message} Press "Try again" to send them again.`);
        this.btnNext.textContent = 'Try again';
        this.btnNext.disabled = false;
        this.btnNext.onclick = () => this.finishQuiz();
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.quizManager = new NeuroLearnQuizManager();
});
