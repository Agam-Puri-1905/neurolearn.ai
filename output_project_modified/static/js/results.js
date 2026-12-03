// Generate results.js from the NeuroLearn AI spec. 
// Write complete, production-ready code. 
// Every function fully implemented. 

class NeuroLearnResultsManager {
    constructor() {
        this.results = window.resultData;
        this.init();
    }

    init() {
        this.animateScore();
        this.fireConfetti();
        this.setupShare();
    }

    animateScore() {
        const stroke = document.getElementById('score-stroke');
        const text = document.getElementById('score-text');
        const finalScore = this.results.score;
        
        // Stroke offset: 552.9 * (1 - score/100)
        const offset = 552.9 * (1 - (finalScore / 100));
        setTimeout(() => {
            stroke.style.strokeDashoffset = offset;
        }, 100);

        // Text count up
        let count = 0;
        const interval = setInterval(() => {
            if (count >= finalScore) {
                count = finalScore;
                clearInterval(interval);
            }
            text.innerText = count;
            count++;
        }, 15);
    }

    fireConfetti() {
        if (this.results.score >= 70) {
            confetti({
                particleCount: 150,
                spread: 70,
                origin: { y: 0.6 },
                colors: ['#7c3aed', '#06b6d4', '#f59e0b', '#10b981']
            });
        }
    }

    setupShare() {
        const btn = document.getElementById('btn-share');
        btn.onclick = async () => {
            const card = document.getElementById('share-card');
            card.style.display = 'flex'; // Temporarily show
            card.style.left = '0';
            
            try {
                const canvas = await html2canvas(card, {
                    backgroundColor: '#0d0d1a',
                    scale: 2,
                    logging: false
                });
                
                const link = document.createElement('a');
                link.download = `NeuroLearn_Achievement_${this.results.name}.png`;
                link.href = canvas.toDataURL("image/png");
                link.click();
            } catch (e) {
                console.error("Capture Error:", e);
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
