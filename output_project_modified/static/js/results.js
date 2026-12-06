// Results page: fills the score ring, celebrates a good score (unless the student prefers
// less movement), and saves the result as a picture on the student's own device.

class NeuroLearnResultsManager {
    constructor() {
        this.results = window.resultData;
        this.showScore();
        if (this.results.score >= 70) this.celebrate();
        this.setupShare();
    }

    showScore() {
        const stroke = document.getElementById('score-stroke');
        stroke.style.transition = 'stroke-dashoffset 600ms ease-out';
        requestAnimationFrame(() => {
            stroke.style.strokeDashoffset = 552.9 * (1 - (this.results.score / 100));
        });
    }

    celebrate() {
        const css = getComputedStyle(document.documentElement);
        const colors = ['--primary', '--reward', '--success'].map(name => css.getPropertyValue(name).trim());
        celebrate({ particleCount: 120, spread: 70, origin: { y: 0.6 }, colors });
    }

    setupShare() {
        const btn = document.getElementById('btn-share');
        const message = document.getElementById('share-message');
        btn.onclick = async () => {
            const card = document.getElementById('share-card');
            card.style.display = 'flex';
            card.style.left = '0';
            message.classList.add('hidden');
            try {
                const background = getComputedStyle(document.documentElement).getPropertyValue('--surface').trim();
                const canvas = await html2canvas(card, { backgroundColor: background, scale: 2, logging: false });
                const link = document.createElement('a');
                link.download = `NeuroLearn_${this.results.name.replace(/[^\w-]+/g, '_')}.png`;
                link.href = canvas.toDataURL('image/png');
                link.click();
            } catch (e) {
                message.textContent = "We couldn't make the picture. Please try again.";
                message.classList.remove('hidden');
            } finally {
                card.style.left = '-1000px';
                card.style.display = 'none';
            }
        };
    }
}

document.addEventListener('DOMContentLoaded', () => {
    new NeuroLearnResultsManager();
});
