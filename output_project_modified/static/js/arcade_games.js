// Arcade games made from the chapter's own facts: Answer Slice, Sort Catcher and Memory Pairs.
// Every piece is a real button, so mouse, touch, keyboard and screen readers all work.
// "Calm" speed (the default for students with any learning need) is slow, never takes points away
// and waits for "Next". "Less movement" (the reading setting or the device setting) stops all movement.
// Needs game_engine.js first, for $, el, shuffled, gameSay and gameFinish.

// Sort Catcher's fall is set in seconds, not pixels, so a small phone screen gives as much time as a big one.
const SPEEDS = { calm: { rise: 35, fallSeconds: 16 }, arcade: { rise: 95, fallSeconds: 8 } };

// Time to read a fact before it starts to fall: about a third of a second a word, 2 to 6 seconds.
function readingSeconds(text) {
    return Math.min(6, Math.max(2, String(text).split(/\s+/).length * 0.33));
}

function speedChoice() {
    return document.querySelector('input[name="game-speed"]:checked')?.value === 'arcade' ? 'arcade' : 'calm';
}

function lessMovement() {
    return document.documentElement.classList.contains('reduce-motion')
        || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

// Sound is on unless the profile is Calm; the student's own choice on this device wins.
function soundOn() {
    const chosen = localStorage.getItem('neurolearn_sound_choice');
    return chosen ? chosen === 'on' : Boolean(window.gameSoundDefault);
}

const soundFiles = {};
function playSound(name) {
    if (!soundOn() || !window.gameAssets) return;
    soundFiles[name] = soundFiles[name] || new Audio(`${window.gameAssets.sounds}${name}.wav`);
    const clip = soundFiles[name].cloneNode();   // a copy, so quick repeats overlap
    clip.volume = 0.6;
    clip.play().catch(() => { /* no sound on this device: the words on screen say the same */ });
}
function tone(good) { playSound(good ? 'right' : 'wrong'); }

// Runs step(seconds) every frame until stopped. Pauses itself when the tab is hidden.
class Mover {
    constructor(step) {
        this.step = step;
        this.running = false;
        this.onHide = () => { if (document.hidden) this.pause(); };
        document.addEventListener('visibilitychange', this.onHide);
    }
    play() {
        if (this.running) return;
        this.running = true;
        this.last = performance.now();
        const frame = (now) => {
            if (!this.running) return;
            this.step(Math.min(0.05, (now - this.last) / 1000));
            this.last = now;
            requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
        this.onChange?.(true);
    }
    pause() { this.running = false; this.onChange?.(false); }
    stop() { this.running = false; document.removeEventListener('visibilitychange', this.onHide); }
}

// Score, progress and a Pause button above the play area.
class ArcadeGame {
    constructor(board) {
        this.board = board;
        this.speed = speedChoice();
        this.still = lessMovement();
        this.score = 0;
        this.timers = [];
        this.keys = (e) => this.onKey?.(e);
        document.addEventListener('keydown', this.keys);
        this.status = el('p', { class: 'font-semibold' });
        this.pauseBtn = el('button', { type: 'button', class: 'btn-secondary px-4 py-2', text: 'Pause' });
        this.pauseBtn.hidden = this.still;
        this.board.append(el('div', { class: 'flex items-center justify-between gap-3 mb-3' }, this.status, this.pauseBtn));
    }
    useMover(step) {
        this.mover = new Mover(step);
        this.mover.onChange = (playing) => {
            this.pauseBtn.textContent = playing ? 'Pause' : 'Play';
            this.pauseBtn.setAttribute('aria-pressed', String(!playing));
        };
        this.pauseBtn.addEventListener('click', () => (this.mover.running ? this.mover.pause() : this.mover.play()));
    }
    later(fn, ms) { this.timers.push(setTimeout(fn, ms)); }
    award(points) { this.score = Math.max(0, this.score + points); }
    nextButton(onNext) {
        const btn = el('button', { type: 'button', class: 'btn-primary px-8 py-3 mt-4', text: 'Next' });
        btn.hidden = true;
        btn.addEventListener('click', onNext);
        return btn;
    }
    // Calm speed waits for the student; arcade speed moves on by itself.
    then(onNext, nextBtn, ms) {
        if (this.speed === 'arcade') { this.later(onNext, ms); return; }
        nextBtn.hidden = false;
        nextBtn.focus();
    }
    stop() {
        this.mover?.stop();
        this.timers.forEach(clearTimeout);
        document.removeEventListener('keydown', this.keys);
    }
}

// ── Answer Slice: answer bubbles float up; slice or tap the right one ──
class AnswerSlice extends ArcadeGame {
    constructor(board, rounds) {
        super(board);
        this.rounds = shuffled(rounds);
        this.index = 0;
        this.question = el('p', { class: 'text-lg md:text-xl font-heading font-semibold mb-3', id: 'slice-question' });
        this.arena = el('div', { class: `game-arena${this.still ? ' is-still' : ''}`, role: 'group', 'aria-labelledby': 'slice-question' });
        this.next = this.nextButton(() => this.advance());
        board.append(this.question, this.arena, this.next);
        this.useMover((dt) => this.tick(dt));

        // Swiping across a bubble slices it, like a blade; tapping or Enter works too.
        let slicing = false;
        this.arena.addEventListener('pointerdown', () => { slicing = true; });
        ['pointerup', 'pointercancel', 'pointerleave'].forEach(t => this.arena.addEventListener(t, () => { slicing = false; }));
        this.arena.addEventListener('pointermove', (e) => {
            if (!slicing) return;
            const bubble = document.elementFromPoint(e.clientX, e.clientY)?.closest('.slice-bubble');
            if (bubble) this.hit(bubble);
        });
        this.round();
    }

    onKey(e) {
        if (!/^[1-4]$/.test(e.key) || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
        const bubble = this.bubbles?.[Number(e.key) - 1];
        if (bubble) { e.preventDefault(); this.hit(bubble.node); }
    }

    showStatus() {
        this.status.textContent = `Question ${this.index + 1} of ${this.rounds.length} · ${this.score} points`;
    }

    round() {
        const r = this.rounds[this.index];
        this.answered = false;
        this.next.hidden = true;
        gameSay('');
        this.showStatus();
        this.question.textContent = r.question;
        const width = this.arena.clientWidth || 320;
        const lane = width / r.options.length;
        const start = this.arena.clientHeight || 400;
        const order = shuffled(r.options.map((_, k) => k));
        this.bubbles = r.options.map((text, k) => {
            const node = el('button', { type: 'button', class: 'slice-bubble', 'aria-keyshortcuts': String(k + 1) },
                el('span', { class: 'slice-key', 'aria-hidden': 'true', text: String(k + 1) }), el('span', { text }));
            node.addEventListener('click', () => this.hit(node));
            node.dataset.right = String(k === r.correct);
            node.style.width = `${Math.max(120, Math.min(lane - 10, 220))}px`;
            // The first bubble is already in view; the others follow just below it.
            const bubble = { node, x: lane * k + 5, y: start - 72 + order.indexOf(k) * 80, gone: false };
            return bubble;
        });
        this.arena.replaceChildren(...this.bubbles.map(b => b.node));
        this.place();
        if (!this.still) this.mover.play();
        this.bubbles[0].node.focus({ preventScroll: true });
    }

    place() {
        if (this.still) return;
        this.bubbles.forEach(b => { b.node.style.transform = `translate(${b.x}px, ${b.y}px)`; });
    }

    tick(dt) {
        const rise = SPEEDS[this.speed].rise * dt;
        const bottom = this.arena.clientHeight;
        let escaped = false;
        this.bubbles.forEach(b => {
            if (b.gone) return;
            b.y -= rise;
            if (b.y < -b.node.offsetHeight) {
                if (b.node.dataset.right === 'true' && this.speed === 'arcade') escaped = true;
                b.y = bottom + 20;   // round it goes again
            }
        });
        if (escaped) {
            this.award(-5);
            this.showStatus();
            gameSay('The answer floated away. Here it comes again!', false);
        }
        this.place();
    }

    hit(node) {
        if (this.answered || node.disabled) return;
        const r = this.rounds[this.index];
        if (node.dataset.right === 'true') {
            this.answered = true;
            this.mover.pause();
            this.award(10);
            tone(true);
            node.classList.add('is-correct', 'is-popped');
            this.bubbles.forEach(b => { b.node.disabled = true; });
            this.showStatus();
            gameSay(`Right! ${r.explanation || ''}`.trim(), true);
            this.next.textContent = this.index + 1 < this.rounds.length ? 'Next' : 'Finish';
            this.then(() => this.advance(), this.next, 1800);
        } else {
            node.disabled = true;
            node.classList.add('is-wrong');
            node.setAttribute('aria-label', `Not this one: ${node.textContent.slice(1)}`);
            tone(false);
            if (this.speed === 'arcade') this.award(-5);
            this.bubbles.find(b => b.node === node).gone = true;
            this.showStatus();
            gameSay('Not that one. Keep looking.', false);
        }
    }

    advance() {
        this.index += 1;
        if (this.index < this.rounds.length) this.round();
        else { this.stop(); gameFinish(`You scored ${this.score} points in Answer Slice. Next, a short quiz.`); }
    }
}

// ── Sort Catcher: steer a falling fact into the True or False basket ──
class SortCatcher extends ArcadeGame {
    constructor(board, facts) {
        super(board);
        this.facts = shuffled(facts);
        this.index = 0;
        this.arena = el('div', { class: `game-arena catch-arena${this.still ? ' is-still' : ''}` });
        this.card = el('div', { class: 'catch-card', id: 'catch-card', 'aria-live': 'polite' });
        this.trueBasket = el('button', { type: 'button', class: 'catch-basket catch-left', 'aria-describedby': 'catch-card' },
            el('i', { class: 'fas fa-check mr-2', 'aria-hidden': 'true' }), 'True');
        this.falseBasket = el('button', { type: 'button', class: 'catch-basket catch-right', 'aria-describedby': 'catch-card' },
            el('i', { class: 'fas fa-xmark mr-2', 'aria-hidden': 'true' }), 'False');
        this.trueBasket.addEventListener('click', () => this.send('true'));
        this.falseBasket.addEventListener('click', () => this.send('false'));
        this.arena.append(this.card, this.trueBasket, this.falseBasket);
        this.next = this.nextButton(() => this.advance());
        board.append(this.arena, this.next);
        this.useMover((dt) => this.tick(dt));
        this.dragging();
        this.drop();
        this.trueBasket.focus({ preventScroll: true });   // so arrow keys steer the fact, not the game menu
    }

    onKey(e) {
        if (this.landed || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
        const lane = { ArrowLeft: 'true', t: 'true', T: 'true', ArrowRight: 'false', f: 'false', F: 'false' }[e.key];
        if (lane) { e.preventDefault(); this.steer(lane); }
        if (e.key === 'ArrowDown' && this.lane) { e.preventDefault(); this.fast = true; }
    }

    dragging() {
        let grab = null;
        this.card.addEventListener('pointerdown', (e) => {
            if (this.still || this.landed) return;
            grab = e.clientX - this.x;
            this.card.setPointerCapture(e.pointerId);
        });
        this.card.addEventListener('pointermove', (e) => {
            if (grab === null) return;
            this.x = Math.max(0, Math.min(this.arena.clientWidth - this.card.offsetWidth, e.clientX - grab));
            this.target = this.x;
        });
        this.card.addEventListener('pointerup', () => {
            if (grab === null) return;
            grab = null;
            const middle = this.x + this.card.offsetWidth / 2;
            this.steer(middle < this.arena.clientWidth / 2 ? 'true' : 'false');
        });
    }

    laneX(lane) {
        const free = this.arena.clientWidth - this.card.offsetWidth;
        return lane === 'true' ? free * 0.03 : lane === 'false' ? free * 0.97 : free / 2;
    }

    steer(lane) {
        this.lane = lane;
        this.target = this.laneX(lane);
        this.trueBasket.classList.toggle('is-chosen', lane === 'true');
        this.falseBasket.classList.toggle('is-chosen', lane === 'false');
        if (this.still) this.land();
    }

    send(lane) {          // tapping a basket sends the fact straight to it
        if (this.landed) return;
        this.steer(lane);
        this.fast = true;
    }

    showStatus() {
        this.status.textContent = `Fact ${this.index + 1} of ${this.facts.length} · ${this.score} points`;
    }

    drop() {
        const fact = this.facts[this.index];
        this.landed = false;
        this.fast = false;
        this.lane = null;
        this.next.hidden = true;
        [this.trueBasket, this.falseBasket].forEach(b => { b.disabled = false; b.classList.remove('is-chosen', 'is-correct', 'is-wrong'); });
        this.card.hidden = false;
        this.card.textContent = fact.statement;
        this.showStatus();
        gameSay(this.still ? 'Is this true or false? Choose a basket.' : 'Read it, then steer: left for True, right for False.');
        this.hold = readingSeconds(fact.statement);   // stays still at the top while the student reads
        this.fallSpeed = 0;
        this.y = 0;
        this.x = this.target = this.laneX(null);
        this.place();
        if (!this.still) this.mover.play();
    }

    place() {
        if (!this.still) this.card.style.transform = `translate(${this.x}px, ${this.y}px)`;
    }

    tick(dt) {
        this.x += (this.target - this.x) * Math.min(1, dt * 10);
        const floor = this.trueBasket.offsetTop - this.card.offsetHeight - 6;
        if (this.hold > 0 && !this.fast) {
            this.hold -= dt;
            this.place();
            return;
        }
        if (!this.fallSpeed) {
            const seconds = Math.max(SPEEDS[this.speed].fallSeconds, readingSeconds(this.facts[this.index].statement) * 2);
            this.fallSpeed = Math.max(10, floor / seconds);
        }
        this.y += (this.fast ? 600 : this.fallSpeed) * dt;
        if (this.y >= floor) {
            this.y = floor;
            if (this.lane) this.land();
            else if (this.speed === 'calm') { this.y = 0; gameSay('Choose a basket: left for True, right for False.'); }
            else this.land();
        }
        this.place();
    }

    land() {
        if (this.landed) return;
        this.landed = true;
        this.mover.pause();
        const fact = this.facts[this.index];
        const truth = fact.answer ? 'true' : 'false';
        const right = this.lane === truth;
        [this.trueBasket, this.falseBasket].forEach(b => { b.disabled = true; });
        const basket = this.lane === 'true' ? this.trueBasket : this.falseBasket;
        if (this.lane) basket.classList.add(right ? 'is-correct' : 'is-wrong');
        this.card.hidden = true;
        this.award(right ? 10 : 0);
        tone(right);
        this.showStatus();
        const why = fact.explanation ? ` ${fact.explanation}` : '';
        gameSay(right ? `Right! It's ${truth}.${why}` : `${this.lane ? 'Not quite' : 'Missed'}. It's ${truth}.${why}`, right);
        this.next.textContent = this.index + 1 < this.facts.length ? 'Next' : 'Finish';
        this.then(() => this.advance(), this.next, right ? 1800 : 3500);
    }

    advance() {
        this.index += 1;
        if (this.index < this.facts.length) this.drop();
        else { this.stop(); gameFinish(`You scored ${this.score} points in Sort Catcher. Next, a short quiz.`); }
    }
}

// ── Memory Pairs: turn over two cards at a time to match an idea with its answer ──
class MemoryPairs extends ArcadeGame {
    constructor(board, pairs) {
        super(board);
        this.pauseBtn.hidden = true;
        this.moves = 0;
        this.found = 0;
        this.pairs = pairs.length;
        this.open = [];
        this.started = performance.now();
        const cards = shuffled(pairs.flatMap((p, i) => [{ pair: i, text: p.a, kind: 'Idea' }, { pair: i, text: p.b, kind: 'Answer' }]));
        const grid = el('div', { class: 'grid grid-cols-2 sm:grid-cols-3 gap-3' });
        this.cards = cards.map((card, n) => {
            const node = el('button', { type: 'button', class: 'memory-card' });
            card.node = node;
            card.label = `Card ${n + 1}`;
            node.addEventListener('click', () => this.flip(card));
            this.cover(card);
            grid.append(node);
            return card;
        });
        board.append(grid);
        if (this.speed === 'arcade') {
            this.clock = setInterval(() => this.showStatus(), 1000);
        }
        this.showStatus();
        gameSay('Turn over two cards. Find each idea and its answer.');
    }

    showStatus() {
        const time = this.speed === 'arcade' ? ` · ${Math.round((performance.now() - this.started) / 1000)}s` : '';
        this.status.textContent = `${this.found} of ${this.pairs} pairs · ${this.moves} turns${time}`;
    }

    cover(card) {
        card.up = false;
        card.node.classList.remove('is-up');
        card.node.replaceChildren(el('span', { 'aria-hidden': 'true', text: '?' }));
        card.node.setAttribute('aria-label', `${card.label}, face down`);
    }

    reveal(card) {
        card.up = true;
        card.node.classList.add('is-up');
        card.node.replaceChildren(el('span', { class: 'memory-kind', text: card.kind }), el('span', { text: card.text }));
        card.node.setAttribute('aria-label', `${card.label}, ${card.kind}: ${card.text}`);
    }

    flip(card) {
        if (card.matched || card.up) return;
        if (this.open.length === 2) this.open.splice(0).forEach(c => this.cover(c));   // a third tap turns the last two back
        this.reveal(card);
        this.open.push(card);
        if (this.open.length < 2) return;
        this.moves += 1;
        const [a, b] = this.open;
        if (a.pair === b.pair) {
            [a, b].forEach(c => { c.matched = true; c.node.classList.add('is-correct'); c.node.setAttribute('aria-label', `${c.node.getAttribute('aria-label')}, matched`); });
            this.open = [];
            this.found += 1;
            this.award(10);
            tone(true);
            gameSay(`A pair! "${a.kind === 'Idea' ? a.text : b.text}" goes with "${a.kind === 'Idea' ? b.text : a.text}".`, true);
            if (this.found === this.pairs) {
                this.later(() => {
                    this.stop();
                    gameFinish(`You found all ${this.pairs} pairs in ${this.moves} turns. Next, a short quiz.`);
                }, 1200);
            }
        } else {
            tone(false);
            gameSay('Not a pair. Remember where they are, then turn over another card.', false);
            if (this.speed === 'arcade') this.later(() => { if (this.open.length === 2) this.open.splice(0).forEach(c => this.cover(c)); }, 1200);
        }
        this.showStatus();
    }

    stop() { super.stop(); clearInterval(this.clock); }
}

// ── Choosing a game, speed and sound ──
const NeuroGames = {
    current: null,
    start(choice) {
        this.current?.stop();
        const board = $('game-board');
        board.replaceChildren();
        board.hidden = false;
        $('game-overlay').hidden = true;
        gameSay('');
        this.choice = choice;
        $('game-title').textContent = window.gameList[choice]?.title || '';
        $('game-instruction').textContent = window.gameList[choice]?.how || '';
        const data = window.arcadeData || {};
        const make = {
            chapter: () => new PracticeGame(board, window.gameType, window.gameData),
            rocket: () => new OwlRocket(board, data.slice || [], window.gameAssets),
            surf: () => new OwlSurf(board, data.slice || [], window.gameAssets),
            slice: () => new AnswerSlice(board, data.slice || []),
            catcher: () => new SortCatcher(board, data.catcher || []),
            pairs: () => new MemoryPairs(board, data.pairs || []),
        }[choice];
        this.current = make ? make() : null;
    },
    // Random, but every game comes up once before any repeats, and never the same one twice in a row.
    // The chapter's own question game is left out: it feels like the quiz that follows. It is used only
    // when no other game can be made, and teachers can still open it with ?game=chapter.
    pick() {
        const all = Object.keys(window.gameList);
        const ready = all.some(g => g !== 'chapter') ? all.filter(g => g !== 'chapter') : all;
        let seen = [];
        try { seen = JSON.parse(localStorage.getItem('neurolearn_games_seen')) || []; } catch (e) { /* start again */ }
        if (!Array.isArray(seen)) seen = [];
        let left = ready.filter(g => !seen.includes(g));
        if (!left.length) {
            const last = seen[seen.length - 1];
            seen = [];
            left = ready.length > 1 ? ready.filter(g => g !== last) : ready;
        }
        const choice = left[Math.floor(Math.random() * left.length)];
        localStorage.setItem('neurolearn_games_seen', JSON.stringify([...seen, choice]));
        return choice;
    },
    another() { this.start(this.pick()); },
};

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('input[name="game-speed"]').forEach(input => {
        input.addEventListener('change', () => NeuroGames.start(NeuroGames.choice));
    });
    const sound = $('game-sound');
    const showSound = () => sound.setAttribute('aria-checked', String(soundOn()));
    showSound();
    sound.addEventListener('click', () => {
        localStorage.setItem('neurolearn_sound_choice', soundOn() ? 'off' : 'on');
        showSound();
    });
    $('play-again').addEventListener('click', () => NeuroGames.another());
    window.practiceGame = NeuroGames;
    if (!Object.keys(window.gameList).length) {
        $('game-title').textContent = 'No game for this chapter yet';
        $('game-instruction').textContent = 'You can go straight to the quiz.';
        return;
    }
    // /game/1?game=rocket opens one game directly, for teachers and for testing.
    const asked = new URLSearchParams(location.search).get('game');
    NeuroGames.start(asked in window.gameList ? asked : NeuroGames.pick());
});
