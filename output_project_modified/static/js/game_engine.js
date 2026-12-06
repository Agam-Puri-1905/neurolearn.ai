// Chapter games drawn on a canvas. Colours come from the page's palette (light, dark or
// high contrast), so they are read from the CSS variables rather than written here.

const GAME_FONT = "'Atkinson Hyperlegible', system-ui, sans-serif";
const GAME_HEADING_FONT = "'Lexend', system-ui, sans-serif";

class NeuroLearnGameEngine {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas.getContext('2d');
        this.width = 800;
        this.height = 500;
        
        // Internal State
        this.type = window.gameType;
        this.rawData = window.gameData;
        this.items = [];
        this.zones = [];
        this.lines = [];
        this.score = 100;
        this.completed = false;
        
        // Interaction State
        this.mouseX = 0;
        this.mouseY = 0;
        this.isDragging = false;
        this.dragElement = null;
        this.offsetX = 0;
        this.offsetY = 0;

        this.readColors();
        // Pick up the new palette when the student changes theme or contrast
        new MutationObserver(() => this.readColors())
            .observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });

        this.init();
    }

    readColors() {
        const css = getComputedStyle(document.documentElement);
        const v = (name) => css.getPropertyValue(name).trim();
        this.colors = {
            ink: v('--ink'), ink2: v('--ink-2'), ink3: v('--ink-3'),
            surface: v('--surface'), surface2: v('--surface-2'),
            primary: v('--primary'), onPrimary: v('--on-primary'),
            success: v('--success'), error: v('--error'),
        };
    }

    init() {
        const loader = document.getElementById('loader');
        if (loader) loader.classList.add('hidden');

        if (!this.rawData || !Array.isArray(this.rawData) || this.rawData.length === 0) {
            this.showErrorState();
            return;
        }

        this.canvas.width = this.width;
        this.canvas.height = this.height;
        this.setupGame();

        // One set of handlers each for mouse and touch (adding both twice made every click count double)
        this.canvas.addEventListener('mousedown', (e) => this.onDown(e));
        this.canvas.addEventListener('mousemove', (e) => this.onMove(e));
        this.canvas.addEventListener('mouseup', (e) => this.onUp(e));
        this.canvas.addEventListener('touchstart', (e) => this.onDown(this.touchToMouse(e)), {passive: false});
        this.canvas.addEventListener('touchmove', (e) => this.onMove(this.touchToMouse(e)), {passive: false});
        this.canvas.addEventListener('touchend', (e) => this.onUp(e), {passive: false});

        this.loop();
    }

    showErrorState() {
        const box = document.getElementById('game-message');
        box.textContent = "This game isn't ready for this chapter. You can go straight to the quiz.";
        box.classList.remove('hidden');
        this.canvas.hidden = true;
    }

    touchToMouse(e) {
        e.preventDefault();
        return {
            clientX: e.touches[0].clientX,
            clientY: e.touches[0].clientY,
            target: this.canvas
        };
    }

    getMousePos(e) {
        const rect = this.canvas.getBoundingClientRect();
        const scaleX = this.canvas.width / rect.width;
        const scaleY = this.canvas.height / rect.height;
        return {
            x: (e.clientX - rect.left) * scaleX,
            y: (e.clientY - rect.top) * scaleY
        };
    }

    setupGame() {
        if (this.type === 'sequence_sort') {
            const spacing = this.width / (this.rawData.length + 1);
            this.rawData.forEach((it, i) => {
                // Drop zone
                this.zones.push({
                    id: i + 1, x: spacing * (i + 1) - 60, y: 150, w: 120, h: 70,
                    correct_id: it.correct_position || it.id, occupiedBy: null
                });
                // Draggable item
                this.items.push({
                    id: it.id, type: 'card', text: it.text,
                    x: 50 + Math.random() * (this.width - 200),
                    y: 320 + Math.random() * 80,
                    w: 120, h: 70, isDragging: false, snapZone: null, correct: false
                });
            });
        } 
        else if (this.type === 'label_match') {
            this.rawData.forEach((it, i) => {
                const zx = 100 + (i % 3) * 230;
                const zy = 100 + Math.floor(i / 3) * 150;
                this.zones.push({
                    id: it.correct_zone || it.id, x: zx, y: zy, w: 160, h: 50,
                    label: it.label, occupiedBy: null
                });
                this.items.push({
                    id: it.correct_zone || it.id, type: 'label', text: it.label,
                    x: 100 + i * 150, y: 420, w: 140, h: 40,
                    isDragging: false, snapZone: null, correct: false,
                    accent: 'primary'
                });
            });
        }
        else if (this.type === 'true_false_blitz') {
            // No clock here: the old countdown did nothing when it reached zero and only added pressure
            this.state = { currIdx: 0, streak: 0 };
            this.items.push({ id: 'true', type: 'btn', text: '✓ True', x: 100, y: 350, w: 280, h: 80, fill: 'primary' });
            this.items.push({ id: 'false', type: 'btn', text: '✗ False', x: 420, y: 350, w: 280, h: 80, fill: 'error' });
        }
        else if (this.type === 'concept_connect') {
            this.state = { currDraw: null };
            const leftItems = this.rawData.map(it => ({ id: 'L_'+it.id, pairId: it.id, text: it.left, type: 'node_L' }));
            const rightItems = this.rawData.map(it => ({ id: 'R_'+it.id, pairId: it.id, text: it.right, type: 'node_R' }));
            const shuffledRight = [...rightItems].sort(() => Math.random() - 0.5);
            
            const vSpace = 400 / leftItems.length;
            leftItems.forEach((it, i) => {
                this.items.push({ ...it, x: 100, y: 80 + i * vSpace, r: 20, connectedTo: null });
            });
            shuffledRight.forEach((it, i) => {
                this.items.push({ ...it, x: 700, y: 80 + i * vSpace, r: 20, connectedTo: null });
            });
        }
        else if (this.type === 'word_builder') {
            const word = this.rawData[0].term;
            const scrambled = this.rawData[0].scrambled;
            const definition = this.rawData[0].definition;
            this.state = { word, definition, slots: [] };
            
            const wSpacing = 60;
            const startX = this.width/2 - (word.length * wSpacing)/2;
            for(let i=0; i<word.length; i++) {
                this.zones.push({ id: i, x: startX + i*wSpacing, y: 200, w: 50, h: 50, expected: word[i], occupiedBy: null });
                this.items.push({
                    id: 'letter_'+i, type: 'letter', text: scrambled[i],
                    x: 100 + Math.random() * (this.width - 200),
                    y: 350 + Math.random() * 80, w: 50, h: 50, 
                    isDragging: false, snapZone: null, correct: false
                });
            }
        }
        else if (this.type === 'code_drop') {
            const questionData = this.rawData[0] || {};
            const questionText = questionData.question || "Drag the proper code below.";
            this.state = { currentQuestion: questionText };
            
            // Answer Drop Zone
            this.zones.push({
                id: 'codezone', 
                x: this.width / 2 - 200, 
                y: 180, 
                w: 400, 
                h: 80,
                expected: questionData.expected_code, 
                occupiedBy: null, 
                label: "Drop Correct Code Here"
            });
            
            // Draggable Snippets
            const choices = questionData.choices || [];
            const wSpacing = this.width / (choices.length + 1);
            choices.forEach((choice, i) => {
                this.items.push({
                    id: 'snippet_' + i, 
                    type: 'card', 
                    text: choice,
                    snippetText: choice,
                    x: wSpacing * (i + 1) - 90, 
                    y: 350, 
                    w: 180, 
                    h: 60,
                    isDragging: false, snapZone: null, correct: false,
                    accent: 'success'
                });
            });
        }
    }

    onDown(e) {
        if(this.completed) return;
        const {x, y} = this.getMousePos(e);
        this.mouseX = x; this.mouseY = y;

        if (this.type === 'true_false_blitz') {
            if (this.state.feedbackMsg) return; // Ignore input while showing feedback
            this.items.forEach(btn => {
                if (x >= btn.x && x <= btn.x + btn.w && y >= btn.y && y <= btn.y + btn.h) {
                    this.evalBlitz(btn.id === 'true');
                }
            });
            return;
        }

        if (this.type === 'concept_connect') {
            const node = this.items.find(it => it.type === 'node_L' && !it.connectedTo && Math.hypot(it.x - x, it.y - y) < it.r);
            if (node) this.state.currDraw = { start: node, x, y };
            return;
        }

        for (let i = this.items.length - 1; i >= 0; i--) {
            const it = this.items[i];
            if (x >= it.x && x <= it.x + it.w && y >= it.y && y <= it.y + it.h) {
                this.isDragging = true;
                this.dragElement = it;
                it.isDragging = true;
                this.offsetX = x - it.x;
                this.offsetY = y - it.y;
                if (it.snapZone) {
                    it.snapZone.occupiedBy = null;
                    it.snapZone = null;
                }
                this.items.push(this.items.splice(i, 1)[0]);
                break;
            }
        }
    }

    onMove(e) {
        const {x, y} = this.getMousePos(e);
        this.mouseX = x; this.mouseY = y;
        if (this.isDragging && this.dragElement) {
            this.dragElement.x = x - this.offsetX;
            this.dragElement.y = y - this.offsetY;
        }
        if (this.state && this.state.currDraw) {
            this.state.currDraw.x = x;
            this.state.currDraw.y = y;
        }
    }

    onUp(e) {
        if (this.type === 'concept_connect' && this.state.currDraw) {
            const target = this.items.find(it => it.type === 'node_R' && !it.connectedTo && Math.hypot(it.x - this.mouseX, it.y - this.mouseY) < it.r);
            if (target && target.pairId === this.state.currDraw.start.pairId) {
                this.state.currDraw.start.connectedTo = target;
                target.connectedTo = this.state.currDraw.start;
                this.lines.push({ n1: this.state.currDraw.start, n2: target });
                this.checkWin();
            }
            this.state.currDraw = null;
        }

        if (this.isDragging && this.dragElement) {
            const it = this.dragElement;
            it.isDragging = false;
            let bestZone = this.zones.find(z => !z.occupiedBy && Math.abs(z.x + z.w/2 - (it.x + it.w/2)) < (it.w/2 + z.w/2 - 20) && Math.abs(z.y + z.h/2 - (it.y + it.h/2)) < (it.h/2 + z.h/2 - 20));
            
            if (bestZone) {
                it.x = bestZone.x + (bestZone.w - it.w)/2;
                it.y = bestZone.y + (bestZone.h - it.h)/2;
                it.snapZone = bestZone;
                bestZone.occupiedBy = it;
                this.checkWin();
            }
            this.isDragging = false;
            this.dragElement = null;
        }
    }

    evalBlitz(choice) {
        const curr = this.rawData[this.state.currIdx];
        const isCorrect = choice === curr.answer;
        
        this.state.lastRight = isCorrect;
        if (isCorrect) {
            this.state.streak++;
            this.state.feedbackMsg = 'Correct';
            this.spawnConfetti(this.mouseX, this.mouseY);
        } else {
            this.state.streak = 0;
            this.state.feedbackMsg = 'Not quite';
        }

        // Show feedback, then move on (longer when there is an explanation to read)
        setTimeout(() => {
            this.state.feedbackMsg = null;
            this.state.currIdx++;
            if (this.state.currIdx >= this.rawData.length) {
                this.triggerWin();
            }
        }, isCorrect ? 1500 : 4000);
    }

    checkWin() {
        let win = false;
        if (this.type === 'concept_connect') {
            win = this.items.filter(it => it.type === 'node_L').every(it => it.connectedTo);
        } else if (this.type === 'code_drop') {
            // For code_drop, check if the dropped item's snippetText matches expected
            win = this.zones.every(z => z.occupiedBy && z.occupiedBy.snippetText === z.expected);
        } else {
            win = this.zones.every(z => z.occupiedBy);
        }
        
        if (win) {
            document.getElementById('submit-board-container').classList.remove('hidden');
        }
    }

    triggerWin() {
        this.completed = true;
        const overlay = document.getElementById('game-overlay');
        overlay.classList.remove('opacity-0', 'pointer-events-none', 'scale-95');
        celebrate({ particleCount: 150, spread: 70, origin: { y: 0.6 } });
    }

    loop() {
        requestAnimationFrame(() => this.loop());
        this.ctx.clearRect(0, 0, this.width, this.height);
        this.draw();
    }

    draw() {
        const ctx = this.ctx;
        const c = this.colors;
        ctx.textAlign = 'center';

        // Drop zones
        this.zones.forEach(z => {
            ctx.setLineDash([6, 6]);
            ctx.lineWidth = 2;
            ctx.strokeStyle = c.ink3;
            ctx.strokeRect(z.x, z.y, z.w, z.h);
            ctx.setLineDash([]);
            if (z.label) {
                ctx.fillStyle = c.ink2;
                ctx.font = `15px ${GAME_FONT}`;
                ctx.fillText(z.label, z.x + z.w/2, z.y - 10);
            }
        });

        // Lines between matched ideas
        this.lines.forEach(l => {
            ctx.beginPath();
            ctx.moveTo(l.n1.x, l.n1.y); ctx.lineTo(l.n2.x, l.n2.y);
            ctx.strokeStyle = c.success; ctx.lineWidth = 3; ctx.stroke();
        });
        if (this.state && this.state.currDraw) {
            ctx.beginPath();
            ctx.moveTo(this.state.currDraw.start.x, this.state.currDraw.start.y);
            ctx.lineTo(this.state.currDraw.x, this.state.currDraw.y);
            ctx.strokeStyle = c.primary; ctx.lineWidth = 2; ctx.setLineDash([6, 6]); ctx.stroke(); ctx.setLineDash([]);
        }

        // True or false
        if (this.type === 'true_false_blitz' && !this.completed) {
            const curr = this.rawData[this.state.currIdx];
            if (!curr) return;

            if (this.state.feedbackMsg) {
                ctx.fillStyle = this.state.lastRight ? c.success : c.error;
                ctx.font = `bold 40px ${GAME_HEADING_FONT}`;
                ctx.fillText(this.state.feedbackMsg, 400, 160);
                if (!this.state.lastRight) {
                    ctx.font = `18px ${GAME_FONT}`;
                    ctx.fillStyle = c.ink;
                    this.wrapText(ctx, curr.explanation || 'Look back at the lesson for this one.', 400, 240, 560, 26);
                }
            } else {
                ctx.fillStyle = c.ink; ctx.font = `24px ${GAME_HEADING_FONT}`;
                this.wrapText(ctx, curr.statement || '', 400, 180, 600, 32);
            }

            ctx.fillStyle = c.ink2; ctx.font = `16px ${GAME_FONT}`;
            ctx.fillText(`Statement ${this.state.currIdx + 1} of ${this.rawData.length}  ·  ${this.state.streak} right in a row`, 400, 50);
        }

        // Code question
        if (this.type === 'code_drop' && !this.completed) {
            ctx.fillStyle = c.ink; ctx.font = `20px ${GAME_HEADING_FONT}`;
            this.wrapText(ctx, this.state.currentQuestion || 'Drag the correct code:', 400, 80, 600, 30);
        }

        // Cards, letters, buttons and dots
        this.items.forEach(it => {
            if (it.type.includes('node')) {
                ctx.beginPath(); ctx.arc(it.x, it.y, it.r, 0, Math.PI*2);
                ctx.fillStyle = it.connectedTo ? c.success : c.primary;
                ctx.fill(); ctx.strokeStyle = c.surface; ctx.lineWidth = 2; ctx.stroke();
                ctx.fillStyle = c.ink; ctx.font = `15px ${GAME_FONT}`;
                ctx.textAlign = it.type === 'node_L' ? 'right' : 'left';
                ctx.fillText(it.text, it.x + (it.type === 'node_L' ? -30 : 30), it.y + 5);
                ctx.textAlign = 'center';
                return;
            }

            ctx.fillStyle = it.fill ? c[it.fill] : (it.isDragging ? c.surface2 : c.surface);
            this.roundRect(ctx, it.x, it.y, it.w, it.h, 10); ctx.fill();
            ctx.strokeStyle = it.fill ? c[it.fill] : c[it.accent || 'primary'];
            ctx.lineWidth = it.isDragging ? 3 : 2; ctx.stroke();

            ctx.fillStyle = it.fill ? c.onPrimary : c.ink;
            ctx.font = it.type === 'btn' ? `bold 22px ${GAME_HEADING_FONT}` : `15px ${GAME_FONT}`;
            this.wrapText(ctx, it.text, it.x + it.w/2, it.y + it.h/2 + 5, it.w - 10, 18);
        });
    }

    roundRect(ctx, x, y, w, h, r) {
        ctx.beginPath(); ctx.moveTo(x+r, y); ctx.lineTo(x+w-r, y); ctx.quadraticCurveTo(x+w, y, x+w, y+r);
        ctx.lineTo(x+w, y+h-r); ctx.quadraticCurveTo(x+w, y+h, x+w-r, y+h); ctx.lineTo(x+r, y+h);
        ctx.quadraticCurveTo(x, y+h, x, y+h-r); ctx.lineTo(x, y+r); ctx.quadraticCurveTo(x, y, x+r, y); ctx.closePath();
    }

    wrapText(ctx, text, x, y, maxWidth, lineHeight) {
        const words = text.split(' ');
        let line = '';
        let lines = [];
        for (let n = 0; n < words.length; n++) {
            let testLine = line + words[n] + ' ';
            if (ctx.measureText(testLine).width > maxWidth && n > 0) {
                lines.push(line); line = words[n] + ' ';
            } else { line = testLine; }
        }
        lines.push(line);
        lines.forEach((l, i) => ctx.fillText(l, x, y + (i * lineHeight) - (lines.length * lineHeight / 2)));
    }

    spawnConfetti(x, y) {
        celebrate({ particleCount: 40, spread: 50, origin: { x: x / window.innerWidth, y: y / window.innerHeight } });
    }
}

document.addEventListener('DOMContentLoaded', () => {
    window.engineApp = new NeuroLearnGameEngine('game-canvas');
});
