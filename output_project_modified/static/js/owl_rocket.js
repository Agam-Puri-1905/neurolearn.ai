// Owl Rocket: fly, collect stars, dodge storm clouds, then boost into the right answer.
// Each right answer lifts the rocket higher, from the meadow to space, so the scenery is the progress bar.
//
// Arcade speed (Lively): quick flying, storm clouds, a bonus for a fast answer.
// Calm speed (Balanced and Calm): slow flying, no storm clouds, no bonus bar, nothing is ever taken away.
// "Less movement": no flying at all, only the answers, and they appear in place.
// The answers also exist as real buttons for screen readers. Needs arcade_games.js first.

const ROCKET_ART = {
    skies: [[0x8fd3f4, 0xe6f7d9], [0x5aa9e6, 0xffe3b3], [0x4a4e9c, 0xffa987], [0x1b1f4b, 0x5b3f8c], [0x0b0d26, 0x1f2a5c]],
    drift: [['cloud', 'cloud', 'cloud'], ['cloud', 'airplane', 'cloud'], ['cloud', 'glowing_star', 'cloud'],
        ['comet', 'satellite', 'glowing_star'], ['ringed_planet', 'comet', 'satellite']],
    lanes: [0x1f6f6b, 0x8a5a00, 0x6a3fa0, 0xa83a5b],
    card: 0xffffff, ink: '#1F2933', good: 0x1e6b3a, bad: 0xb42318,
};
const ROCKET_SPEEDS = {
    arcade: { flightMs: 8000, drift: 230, starGap: 420, stormGap: 1500, bonusMs: 12000 },
    calm: { flightMs: 7000, drift: 110, starGap: 850, stormGap: 0, bonusMs: 0 },
};

function loadPhaser(src) {
    if (window.Phaser) return Promise.resolve();
    return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = src;
        script.onload = resolve;
        script.onerror = () => { script.remove(); reject(new Error('game engine did not load')); };
        document.head.append(script);
    });
}

class OwlRocket extends ArcadeGame {
    constructor(board, rounds, assets) {
        super(board);
        this.assets = assets;
        this.queue = shuffled(rounds).map(r => ({ ...r, again: false }));
        this.total = this.queue.length;
        this.right = 0;
        this.stars = 0;
        this.streak = 0;
        this.height = 0;              // right answers so far decide the scenery
        this.phase = 'loading';
        this.pace = ROCKET_SPEEDS[this.speed];
        this.lanes = Math.max(...this.queue.map(r => r.options.length));

        this.question = el('p', { class: 'rocket-question', id: 'rocket-question', role: 'status', text: 'Getting the rocket ready…' });
        this.stage = el('div', { class: 'rocket-stage' });
        this.choices = el('div', { class: 'sr-only', role: 'group', 'aria-labelledby': 'rocket-question' });
        this.next = this.nextButton(() => this.advance());
        this.pauseBtn.disabled = true;
        this.pauseBtn.addEventListener('click', () => this.setPaused(!this.paused));
        this.onHide = () => { if (document.hidden && this.scene && !this.still) this.setPaused(true); };
        document.addEventListener('visibilitychange', this.onHide);
        board.append(this.question, this.stage, this.choices, this.next);
        this.showStatus();
        loadPhaser(assets.phaser).then(() => { if (!this.stopped) this.build(); }, () => this.unavailable());
    }

    unavailable() {
        this.question.textContent = "The rocket couldn't load. Check the internet connection, or play another game.";
        this.question.after(el('button', { type: 'button', class: 'btn-primary px-6 py-3', text: 'Play another game', onclick: () => NeuroGames.another() }));
    }

    // ---- Setting the stage ----
    build() {
        const game = this;
        this.w = Math.max(260, Math.round(this.stage.clientWidth));
        this.laneH = 86;
        this.h = this.lanes * this.laneH + 16;
        this.dpr = Math.min(2, window.devicePixelRatio || 1);
        this.rocketX = this.w < 480 ? 42 : 80;
        this.phaser = new Phaser.Game({
            type: Phaser.AUTO, parent: this.stage, transparent: false, banner: false,
            width: this.w * this.dpr, height: this.h * this.dpr,
            scale: { mode: Phaser.Scale.NONE, zoom: 1 / this.dpr },
            audio: { noAudio: true },       // sounds are played by the page, see playSound
            input: { touch: { capture: true } },
            scene: {
                preload() { game.preload(this); },
                create() { game.create(this); },
                update(time, delta) { game.update(Math.min(50, delta)); },
            },
        });
    }

    preload(scene) {
        const size = 64 * this.dpr;
        const names = new Set(['owl', 'rocket', 'star', 'cloud_with_lightning', 'deciduous_tree', 'evergreen_tree', 'sunflower', ...ROCKET_ART.drift.flat()]);
        names.forEach(name => scene.load.svg(name, `${this.assets.pictures}${name}.svg`, { width: size, height: size }));
    }

    create(scene) {
        this.scene = scene;
        scene.cameras.main.setOrigin(0, 0).setZoom(this.dpr);
        const dot = scene.make.graphics({ add: false });
        dot.fillStyle(0xffffff).fillCircle(8, 8, 8).generateTexture('dot', 16, 16);

        this.sky = scene.add.graphics().setDepth(0);
        this.skyColours = [...ROCKET_ART.skies[0]];
        this.paintSky();
        this.ground = scene.add.container(0, this.h).setDepth(2);
        const hill = scene.add.graphics();
        hill.fillStyle(0x7cc47f).fillEllipse(this.w * 0.25, 24, this.w * 0.9, 90).fillStyle(0x5fae6b).fillEllipse(this.w * 0.85, 30, this.w * 0.9, 100);
        this.ground.add(hill);
        ['deciduous_tree', 'sunflower', 'evergreen_tree', 'sunflower', 'deciduous_tree'].forEach((name, i) =>
            this.ground.add(this.picture(name, this.w * (0.08 + i * 0.22), -30 + (i % 2) * 12, name === 'sunflower' ? 24 : 46)));

        this.drifting = [0, 1, 2].map(i => this.picture('cloud', this.w * (0.35 + i * 0.3), 30 + i * this.h * 0.3, 46).setAlpha(0.75).setDepth(1));
        this.dressSky();
        this.flyers = scene.add.group();

        this.flame = scene.add.particles(0, 0, 'dot', {
            speedX: { min: -170, max: -90 }, speedY: { min: -18, max: 18 }, lifespan: 420, frequency: 28,
            scale: { start: 0.7, end: 0 }, alpha: { start: 0.9, end: 0 }, tint: [0xffd166, 0xff9f43, 0xff6b57], emitting: !this.still,
        }).setDepth(8);
        this.sparks = scene.add.particles(0, 0, 'star', {
            speed: { min: 90, max: 240 }, lifespan: 800, scale: { start: 0.34 / this.dpr, end: 0 }, rotate: { start: 0, end: 220 }, gravityY: 180, emitting: false,
        }).setDepth(12);

        // The rocket picture points up and to the right, so it is turned to fly forwards.
        this.ship = scene.add.container(this.rocketX, this.h / 2, [
            this.picture('rocket', 0, 8, 58).setRotation(Math.PI / 4),
            this.picture('owl', -2, -17, 38),
        ]).setDepth(10);
        this.targetY = this.h / 2;

        const steer = (p) => {
            if (this.paused) return;
            if (this.phase === 'fly') this.targetY = p.worldY;
            else if (this.phase === 'ask') this.aim(Math.floor((p.worldY - 8) / this.laneH));
        };
        scene.input.on('pointermove', (p) => { if (p.isDown || !p.wasTouch) steer(p); });
        scene.input.on('pointerdown', (p) => {
            steer(p);
            if (this.phase === 'ask' && !this.paused) this.boost();
        });
        this.held = {};
        this.keysUp = (e) => { this.held[e.key] = false; };
        document.addEventListener('keyup', this.keysUp);
        this.startScreen();
    }

    picture(name, x, y, size) { return this.scene.add.image(x, y, name).setDisplaySize(size, size); }

    paintSky() {
        const [top, bottom] = this.skyColours;
        this.sky.clear().fillGradientStyle(top, top, bottom, bottom, 1).fillRect(0, 0, this.w, this.h);
        if (this.scene.sys.renderer.type === Phaser.CANVAS) this.sky.clear().fillStyle(top).fillRect(0, 0, this.w, this.h);
    }

    level() { return Math.min(ROCKET_ART.skies.length - 1, Math.floor(this.height / this.total * ROCKET_ART.skies.length)); }

    dressSky() {
        ROCKET_ART.drift[this.level()].forEach((name, i) => {
            const size = name === 'ringed_planet' ? 84 : name === 'cloud' ? 52 : 34;
            this.drifting[i].setTexture(name).setDisplaySize(size, size);
        });
    }

    // Climb: the meadow drops away and the sky changes colour.
    climb() {
        const from = [...this.skyColours];
        const to = ROCKET_ART.skies[this.level()];
        const mix = (a, b, t) => {
            const c = Phaser.Display.Color.Interpolate.ColorWithColor(Phaser.Display.Color.ValueToColor(a), Phaser.Display.Color.ValueToColor(b), 100, t * 100);
            return Phaser.Display.Color.GetColor(c.r, c.g, c.b);
        };
        const paint = (t) => { this.skyColours = from.map((c, i) => mix(c, to[i], t)); this.paintSky(); };
        this.dressSky();
        if (this.still) { paint(1); this.ground.setVisible(false); return; }
        this.scene.tweens.addCounter({ from: 0, to: 1, duration: 1200, onUpdate: (tw) => paint(tw.getValue()) });
        this.scene.tweens.add({ targets: this.ground, y: this.h + 140, duration: 1400, ease: 'Quad.easeIn' });
    }

    startScreen() {
        this.phase = 'ready';
        this.question.textContent = this.still
            ? 'Help the owl reach space. Pick the right answer to climb higher.'
            : 'Help the owl reach space! Steer to catch stars, then fly into the right answer.';
        this.startBtn = el('button', { type: 'button', class: 'btn-primary rocket-start px-8 py-4 text-lg', text: 'Launch' });
        this.startBtn.addEventListener('click', () => {
            this.startBtn.remove();
            this.pauseBtn.disabled = false;
            playSound('boost');
            this.board.scrollIntoView({ block: 'start', behavior: this.still ? 'auto' : 'smooth' });   // all of it on a phone
            this.fly();
        });
        this.stage.append(this.startBtn);
        this.startBtn.focus({ preventScroll: true });
    }

    showStatus() {
        const stars = this.still ? '' : ` · ${this.stars} ${this.stars === 1 ? 'star' : 'stars'}`;
        this.status.textContent = `${this.right} of ${this.total} answered · ${this.score} points${stars}`;
    }

    setPaused(on) {
        if (!this.scene || ['loading', 'ready', 'over'].includes(this.phase)) return;
        this.paused = on;
        if (on) { this.scene.tweens.pauseAll(); this.flame.pause(); } else { this.scene.tweens.resumeAll(); this.flame.resume(); }
        this.pauseBtn.textContent = on ? 'Play' : 'Pause';
        this.pauseBtn.setAttribute('aria-pressed', String(on));
    }

    // ---- Flying ----
    fly() {
        gameSay('');
        this.next.hidden = true;
        this.clearCards();
        if (this.still) { this.ask(); return; }
        this.phase = 'fly';
        this.question.textContent = this.speed === 'arcade' ? 'Catch the stars and dodge the storm clouds!' : 'Catch the stars!';
        this.flightLeft = this.pace.flightMs;
        this.starIn = 200;
        this.stormIn = this.pace.stormGap;
        this.wave = Math.random() * 6;
        this.targetY = this.ship.y;
    }

    update(ms) {
        if (!this.ship || this.paused || this.phase === 'over') return;
        const dt = ms / 1000;
        if (!this.still) {
            this.clock = (this.clock || 0) + dt;
            this.drifting.forEach((p, i) => {
                p.x -= this.pace.drift * (0.12 + i * 0.05) * dt;
                if (p.x < -50) { p.x = this.w + 50; p.y = 24 + Math.random() * (this.h - 60); }
            });
        }
        if (this.phase === 'fly') this.flyStep(ms, dt);
        if (this.phase === 'ask' && this.bonusLeft > 0) {
            this.bonusLeft = Math.max(0, this.bonusLeft - ms);
            this.bonusBar.setScale(this.bonusLeft / this.pace.bonusMs, 1);
        }
        if (this.phase === 'fly' || this.phase === 'ask') {
            const move = this.targetY - this.ship.y;
            this.ship.y = this.still ? this.targetY : this.ship.y + move * Math.min(1, dt * 9);
            this.ship.setRotation(this.still ? 0 : Phaser.Math.Clamp(move * 0.006, -0.35, 0.35));
        }
        this.flame.setPosition(this.ship.x - 30, this.ship.y + 8);
    }

    flyStep(ms, dt) {
        const push = (this.held.ArrowDown ? 1 : 0) - (this.held.ArrowUp ? 1 : 0);
        if (push) this.targetY = this.ship.y + push * 60;
        this.targetY = Phaser.Math.Clamp(this.targetY, 34, this.h - 34);

        this.flightLeft -= ms;
        this.starIn -= ms;
        this.stormIn -= ms;
        const arriving = this.flightLeft > (this.w / this.pace.drift) * 350;   // none so late that they bump into the answers
        if (arriving && this.starIn <= 0) {
            this.starIn = this.pace.starGap;
            this.wave += 0.55;
            this.flyer('star', this.h / 2 + Math.sin(this.wave) * (this.h / 2 - 44), 30);
        }
        if (arriving && this.pace.stormGap && this.stormIn <= 0) {
            this.stormIn = this.pace.stormGap;
            this.flyer('cloud_with_lightning', 40 + Math.random() * (this.h - 80), 54);
        }
        this.flyers.getChildren().slice().forEach(f => {
            f.x -= this.pace.drift * dt;
            if (f.kind === 'star') f.rotation += dt * 1.5;
            const near = Phaser.Math.Distance.Between(f.x, f.y, this.ship.x, this.ship.y) < (f.kind === 'star' ? 40 : 38);
            if (near && !f.hit) this.touch(f);
            if (f.x < -40) f.destroy();
        });
        if (this.flightLeft <= 0) { this.flyers.clear(true, true); this.ask(); }
    }

    flyer(kind, y, size) {
        const f = this.picture(kind, this.w + 40, y, size).setDepth(6);
        f.kind = kind;
        this.flyers.add(f);
    }

    touch(f) {
        f.hit = true;
        if (f.kind === 'star') {
            this.stars += 1;
            this.award(1);
            playSound('star');
            this.sparks.emitParticleAt(f.x, f.y, 4);
            f.destroy();
        } else {
            this.award(-2);
            playSound('bump');
            this.floatText('-2', f.x + 20, f.y, '#B42318');
            this.scene.tweens.add({ targets: this.ship, angle: { from: -16, to: 0 }, duration: 350, ease: 'Back.easeOut' });
            f.setAlpha(0.45);
        }
        this.showStatus();
    }

    // ---- Answering ----
    ask() {
        const r = this.queue[0];
        this.phase = 'ask';
        this.lane = null;
        this.bonusLeft = this.still ? 0 : this.pace.bonusMs;
        this.question.textContent = r.question;
        this.clearCards();
        const left = this.rocketX + 46;
        const width = this.w - left - 8;
        this.targetY = this.h / 2;
        this.cards = r.options.map((text, k) => this.card(text, k, left, width));
        this.choices.replaceChildren(...r.options.map((text, k) =>
            el('button', { type: 'button', tabindex: '-1', text: `${k + 1}. ${text}`, onclick: () => this.pick(k) })));
        if (this.bonusLeft) {
            this.bonusBar = this.scene.add.rectangle(0, 0, this.w, 6, 0xffd166).setOrigin(0, 0).setDepth(11);
        }
        // Say what to do once, in the first two questions.
        if (this.right + (r.again ? 1 : 0) < 2) gameSay('Tap an answer to fly into it. Or use the up and down arrows and Enter, or keys 1 to 4.');
        else gameSay('');
    }

    card(text, k, left, width) {
        const y = 8 + this.laneH * k + this.laneH / 2;
        const high = this.laneH - 12;
        const box = this.scene.add.graphics();
        const paint = (edge, thick) => box.clear().fillStyle(ROCKET_ART.card).fillRoundedRect(0, -high / 2, width, high, 16)
            .fillStyle(ROCKET_ART.lanes[k % 4]).fillRoundedRect(0, -high / 2, 34, high, { tl: 16, bl: 16, tr: 0, br: 0 })
            .lineStyle(thick, edge).strokeRoundedRect(0, -high / 2, width, high, 16);
        paint(ROCKET_ART.lanes[k % 4], 2);
        const style = { fontFamily: 'Atkinson Hyperlegible, Lexend, sans-serif', fontStyle: 'bold', resolution: this.dpr };
        const tag = this.scene.add.text(17, 0, String(k + 1), { ...style, fontSize: '18px', color: '#FFFFFF' }).setOrigin(0.5);
        const label = this.scene.add.text(44, 0, text, { ...style, fontSize: '18px', color: ROCKET_ART.ink, wordWrap: { width: width - 54, useAdvancedWrap: true } }).setOrigin(0, 0.5);
        for (let size = 17; size >= 12 && label.height > high - 6; size--) label.setFontSize(size);
        const card = this.scene.add.container(this.still ? left : this.w + 30, y, [box, tag, label]).setDepth(5);
        Object.assign(card, { paint, label, k });
        if (!this.still) this.scene.tweens.add({ targets: card, x: left, duration: 380, delay: k * 70, ease: 'Back.easeOut' });
        return card;
    }

    clearCards() {
        (this.cards || []).forEach(c => c.destroy());
        this.cards = [];
        this.bonusBar?.destroy();
        this.choices.replaceChildren();
    }

    aim(k) {
        if (this.phase !== 'ask') return;
        this.lane = Phaser.Math.Clamp(k, 0, this.cards.length - 1);
        this.targetY = this.cards[this.lane].y;
        this.cards.forEach(c => c.paint(ROCKET_ART.lanes[c.k % 4], c.k === this.lane ? 5 : 2));
    }

    pick(k) { if (this.phase === 'ask' && !this.paused && this.cards[k]) { this.aim(k); this.boost(); } }

    // The rocket shoots into the chosen card.
    boost() {
        if (this.phase !== 'ask' || this.lane === null) return;
        this.phase = 'boost';
        const card = this.cards[this.lane];
        if (this.still) { this.ship.y = card.y; this.land(card); return; }
        playSound('boost');
        this.ship.setRotation(0);
        this.scene.tweens.add({
            targets: this.ship, x: this.rocketX + 30, y: card.y, duration: 260, ease: 'Quad.easeIn',
            onComplete: () => this.land(card),
        });
    }

    land(card) {
        const r = this.queue.shift();
        const good = card.k === r.correct;
        const answer = this.cards[r.correct];
        this.phase = 'told';
        this.choices.replaceChildren();
        this.bonusBar?.destroy();
        answer.paint(ROCKET_ART.good, 6);
        answer.label.setText(`✓ ${answer.label.text}`);
        this.cards.forEach(c => { if (c !== answer && c !== card) c.setAlpha(0.45); });
        const back = { targets: this.ship, x: this.rocketX, duration: 500, ease: 'Quad.easeOut' };
        if (good) {
            this.streak += 1;
            const quick = this.pace.bonusMs ? Math.ceil(5 * this.bonusLeft / this.pace.bonusMs) : 0;
            const points = 10 + quick + (this.streak >= 3 ? 5 : 0);
            this.award(points);
            this.right += 1;
            this.height += 1;
            playSound('right');
            this.floatText(`+${points}`, this.w / 2, card.y - 20, '#1E6B3A');
            if (!this.still) {
                this.sparks.emitParticleAt(card.x + 40, card.y, this.speed === 'arcade' ? 22 : 10);
                this.scene.tweens.add(this.speed === 'arcade' ? { ...back, angle: { from: 0, to: -360 }, onComplete: () => this.ship.setAngle(0) } : back);
            }
            this.climb();
            gameSay(`Right!${this.streak >= 3 ? ` ${this.streak} in a row!` : ''} ${r.explanation || ''}`.trim(), true);
        } else {
            this.streak = 0;
            card.paint(ROCKET_ART.bad, 6);
            card.label.setText(`✗ ${card.label.text}`);
            playSound('wrong');
            if (!this.still) this.scene.tweens.add(back);
            if (r.again) this.right += 1; else this.queue.push({ ...r, again: true });   // one more try later on
            gameSay(`Not quite. The answer is "${r.options[r.correct]}". ${r.explanation || ''}${r.again ? '' : ' This one will come back later.'}`, false);
        }
        this.showStatus();
        // After a mistake the game always waits, so there is time to read why.
        if (good) this.then(() => this.advance(), this.next, 1900);
        else { this.next.hidden = false; this.next.focus(); }
    }

    advance() {
        if (this.phase !== 'told' || this.stopped) return;
        if (this.paused) { this.later(() => this.advance(), 400); return; }
        if (this.queue.length) { this.fly(); return; }
        this.phase = 'over';
        playSound('win');
        const stars = this.still ? '' : ` and caught ${this.stars} ${this.stars === 1 ? 'star' : 'stars'}`;
        gameFinish(`The owl made it! You scored ${this.score} points${stars}.`);
        this.stop();
    }

    floatText(text, x, y, colour) {
        if (this.still) return;
        const label = this.scene.add.text(x, y, text, {
            fontFamily: 'Lexend, sans-serif', fontStyle: 'bold', fontSize: '26px', color: colour, stroke: '#FFFFFF', strokeThickness: 5, resolution: this.dpr,
        }).setOrigin(0.5).setDepth(13);
        this.scene.tweens.add({ targets: label, y: y - 46, alpha: 0, duration: 900, ease: 'Quad.easeOut', onComplete: () => label.destroy() });
    }

    onKey(e) {
        if (!this.scene || this.phase === 'over' || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
        const arrow = { ArrowUp: -1, ArrowDown: 1 }[e.key];
        if (arrow && (this.phase === 'fly' || this.phase === 'ask')) {
            e.preventDefault();
            this.held[e.key] = true;
            if (this.phase === 'ask' && !this.paused) this.aim(this.lane === null ? (arrow > 0 ? 0 : this.cards.length - 1) : this.lane + arrow);
        } else if (/^[1-4]$/.test(e.key)) {
            this.pick(Number(e.key) - 1);
        } else if (e.key === 'Enter' && this.phase === 'ask' && this.lane !== null && !this.paused && !e.target.closest('button, a')) {
            e.preventDefault();
            this.boost();
        }
    }

    stop() {
        super.stop();
        this.stopped = true;
        document.removeEventListener('visibilitychange', this.onHide);
        document.removeEventListener('keyup', this.keysUp);
        this.phaser?.destroy(true);
        this.phaser = this.scene = this.ship = null;
    }
}
