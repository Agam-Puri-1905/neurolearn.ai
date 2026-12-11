// Owl Surf: ride the waves, tap to jump for fish (and over rocks), then leap onto the right answer.
// Each right answer moves the day on, from sunrise to a starry night, so the sky is the progress bar.
//
// It shares Owl Rocket's answer cards, scoring, "comes back once" retries and screen-reader buttons;
// only the ride is different: Rocket is about steering, Surf is about timing a jump.
// Arcade speed: quicker waves, rocks to jump (-2 if hit), a bonus for a fast answer.
// Calm speed: gentle waves, no rocks, no bonus bar, nothing is ever taken away.
// "Less movement": no ride at all, only the answers.
// Needs arcade_games.js and owl_rocket.js first.

const SURF_ART = {
    skies: [[0xffc3a0, 0xfff1d6], [0x7cc8f2, 0xe2f6ff], [0x8ab8e8, 0xffe3a3], [0x6a4c93, 0xff9f6b], [0x10163a, 0x2b2f6b]],
    sea: [[0x2bb5c9, 0x1b8fb0], [0x22b8d6, 0x1590b8], [0x2aa5c0, 0x17809e], [0x5a6fb0, 0x3a4c8c], [0x1c2c66, 0x111d48]],
    // Where the sun sits, as fractions of the width and height. Kept clear of the owl on the left.
    sun: [[0.62, 0.58], [0.5, 0.14], [0.72, 0.22], [0.86, 0.6], [0.86, 0.6]],
};
const SURF_SPEEDS = {
    arcade: { flightMs: 9000, drift: 210, starGap: 650, stormGap: 1700, bonusMs: 12000 },
    calm: { flightMs: 8000, drift: 120, starGap: 1100, stormGap: 0, bonusMs: 0 },
};
const SURF_JUMP = { speed: 560, gravity: 1350 };   // about 0.8 seconds in the air, about 115 pixels high

class OwlSurf extends OwlRocket {
    constructor(board, rounds, assets) {
        super(board, rounds, assets);
        this.pace = SURF_SPEEDS[this.speed];
        this.question.textContent = 'Waxing the surfboard…';
    }

    build() {
        const game = this;
        this.w = Math.max(260, Math.round(this.stage.clientWidth));
        this.laneH = 86;
        this.h = Math.max(300, this.lanes * this.laneH + 16);
        this.waterY = this.h - 64;
        this.dpr = Math.min(2, window.devicePixelRatio || 1);
        this.rocketX = this.w < 480 ? 42 : 80;
        this.phaser = new Phaser.Game({
            type: Phaser.AUTO, parent: this.stage, transparent: false, banner: false,
            width: this.w * this.dpr, height: this.h * this.dpr,
            scale: { mode: Phaser.Scale.NONE, zoom: 1 / this.dpr },
            audio: { noAudio: true },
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
        ['owl', 'fish', 'tropical_fish', 'rock', 'shark', 'sun', 'crescent_moon', 'star', 'glowing_star', 'cloud',
            'desert_island', 'sailboat', 'whale'].forEach(name =>
            scene.load.svg(name, `${this.assets.pictures}${name}.svg`, { width: size, height: size }));
    }

    create(scene) {
        this.scene = scene;
        scene.cameras.main.setOrigin(0, 0).setZoom(this.dpr);
        const dot = scene.make.graphics({ add: false });
        dot.fillStyle(0xffffff).fillCircle(8, 8, 8).generateTexture('dot', 16, 16);

        this.sky = scene.add.graphics().setDepth(0);
        this.skyColours = [...SURF_ART.skies[0]];
        this.seaColours = [...SURF_ART.sea[0]];
        this.paintSky();
        this.nightStars = Array.from({ length: 14 }, (_, i) =>
            scene.add.image((i * 97) % this.w, 12 + ((i * 53) % Math.max(40, this.waterY - 60)), 'dot')
                .setScale(0.18 + (i % 3) * 0.08).setAlpha(0).setDepth(1));
        const [sx, sy] = SURF_ART.sun[0];
        this.sun = this.picture('sun', this.w * sx, this.h * sy, 58).setDepth(1);
        this.moon = this.picture('crescent_moon', this.w * 0.82, this.h * 0.2, 46).setDepth(1).setAlpha(0);
        this.drifting = [
            this.picture('cloud', this.w * 0.3, 34, 50).setAlpha(0.85).setDepth(1),
            this.picture('desert_island', this.w * 0.75, this.waterY - 16, 58).setDepth(2),
            this.picture('sailboat', this.w * 1.1, this.waterY - 14, 34).setDepth(2),
        ];
        this.seaBack = scene.add.graphics().setDepth(3);
        this.seaFront = scene.add.graphics().setDepth(4);   // below the answer cards (depth 5), so none is hidden
        this.flyers = scene.add.group();
        this.paintSea(0);

        this.flame = scene.add.particles(0, 0, 'dot', {        // spray behind the board (named like Rocket's flame)
            speedX: { min: -150, max: -70 }, speedY: { min: -90, max: -20 }, lifespan: 500, frequency: 40, gravityY: 300,
            scale: { start: 0.5, end: 0 }, alpha: { start: 0.9, end: 0 }, tint: [0xffffff, 0xd6f5ff], emitting: !this.still,
        }).setDepth(8);
        this.sparks = scene.add.particles(0, 0, 'star', {
            speed: { min: 90, max: 240 }, lifespan: 800, scale: { start: 0.34 / this.dpr, end: 0 }, rotate: { start: 0, end: 220 }, gravityY: 180, emitting: false,
        }).setDepth(12);

        const board = scene.add.graphics();
        board.fillStyle(0xff6b4a).fillEllipse(0, 0, 64, 14).fillStyle(0xffc93c).fillEllipse(0, 0, 46, 5);
        this.ship = scene.add.container(this.rocketX, this.waterY, [board, this.picture('owl', 0, -22, 40)]).setDepth(10);
        this.vy = 0;
        this.airborne = false;

        scene.input.on('pointerdown', (p) => {
            if (this.paused) return;
            if (this.phase === 'fly') this.jump();
            else if (this.phase === 'ask') { this.aim(Math.floor((p.worldY - 8) / this.laneH)); this.boost(); }
        });
        this.held = {};
        this.keysUp = (e) => { this.held[e.key] = false; };
        document.addEventListener('keyup', this.keysUp);
        this.startScreen();
    }

    paintSky() {
        if (!this.sky) return;
        const [top, bottom] = this.skyColours;
        this.sky.clear().fillGradientStyle(top, top, bottom, bottom, 1).fillRect(0, 0, this.w, this.h);
        if (this.scene.sys.renderer.type === Phaser.CANVAS) this.sky.clear().fillStyle(top).fillRect(0, 0, this.w, this.h);
    }

    // Two layers of waves. They roll only while riding; with less movement they lie flat.
    paintSea(t) {
        const draw = (g, colour, base, height, length, shift) => {
            g.clear().fillStyle(colour).beginPath().moveTo(0, this.h);
            for (let x = 0; x <= this.w + 8; x += 8) g.lineTo(x, base + Math.sin((x + shift) / length) * height);
            g.lineTo(this.w, this.h).closePath().fillPath();
        };
        const roll = this.still ? 0 : t;
        draw(this.seaBack, this.seaColours[0], this.waterY - 10, 6, 46, roll * 60);
        draw(this.seaFront, this.seaColours[1], this.waterY + 12, 8, 60, roll * 140);
    }

    level() { return Math.min(SURF_ART.skies.length - 1, Math.floor(this.height / this.total * SURF_ART.skies.length)); }

    dressSky() { /* the day changes in climb() */ }

    // The day moves on: the sky and sea change colour, the sun travels, and at night the moon and stars come out.
    climb() {
        const n = this.level();
        const mix = (a, b, t) => {
            const c = Phaser.Display.Color.Interpolate.ColorWithColor(Phaser.Display.Color.ValueToColor(a), Phaser.Display.Color.ValueToColor(b), 100, t * 100);
            return Phaser.Display.Color.GetColor(c.r, c.g, c.b);
        };
        const sky = [...this.skyColours];
        const sea = [...this.seaColours];
        const night = n === SURF_ART.skies.length - 1;
        const paint = (t) => {
            this.skyColours = sky.map((c, i) => mix(c, SURF_ART.skies[n][i], t));
            this.seaColours = sea.map((c, i) => mix(c, SURF_ART.sea[n][i], t));
            this.paintSky();
            this.paintSea(this.clock || 0);
        };
        const [sx, sy] = SURF_ART.sun[n];
        const glow = { sun: night ? 0 : 1, moon: night ? 1 : 0, stars: night ? 0.9 : 0 };
        if (this.still) {
            paint(1);
            this.sun.setPosition(this.w * sx, this.h * sy).setAlpha(glow.sun);
            this.moon.setAlpha(glow.moon);
            this.nightStars.forEach(s => s.setAlpha(glow.stars));
            return;
        }
        this.scene.tweens.addCounter({ from: 0, to: 1, duration: 1200, onUpdate: (tw) => paint(tw.getValue()) });
        this.scene.tweens.add({ targets: this.sun, x: this.w * sx, y: this.h * sy, alpha: glow.sun, duration: 1400, ease: 'Sine.easeInOut' });
        this.scene.tweens.add({ targets: this.moon, alpha: glow.moon, duration: 1400 });
        this.scene.tweens.add({ targets: this.nightStars, alpha: glow.stars, duration: 1400 });
    }

    startScreen() {
        this.phase = 'ready';
        this.question.textContent = this.still
            ? 'Help the owl surf from sunrise to night. Pick the right answer to move the day on.'
            : 'Surf from sunrise to night! Tap to jump for fish, then leap onto the right answer.';
        this.startBtn = el('button', { type: 'button', class: 'btn-primary rocket-start px-8 py-4 text-lg', text: 'Surf!' });
        this.startBtn.addEventListener('click', () => {
            this.startBtn.remove();
            this.pauseBtn.disabled = false;
            playSound('boost');
            this.board.scrollIntoView({ block: 'start', behavior: this.still ? 'auto' : 'smooth' });
            this.fly();
        });
        this.stage.append(this.startBtn);
        this.startBtn.focus({ preventScroll: true });
    }

    showStatus() {
        const fish = this.still ? '' : ` · ${this.stars} fish`;
        this.status.textContent = `${this.right} of ${this.total} answered · ${this.score} points${fish}`;
    }

    // ---- Riding ----
    fly() {
        gameSay('');
        this.next.hidden = true;
        this.clearCards();
        if (this.ship) {
            this.ship.setPosition(this.rocketX, this.waterY).setAngle(0);
            this.vy = 0;
            this.airborne = false;
        }
        if (this.still) { this.ask(); return; }
        this.phase = 'fly';
        this.question.textContent = this.speed === 'arcade'
            ? 'Tap to jump! Catch the fish and jump over the rocks.'
            : 'Tap to jump and catch the fish!';
        this.flightLeft = this.pace.flightMs;
        this.starIn = 300;
        this.stormIn = this.pace.stormGap;
        if (this.right === 0) gameSay('Tap the sea, or press Space or the up arrow, to jump.');
    }

    jump() {
        if (this.phase !== 'fly' || this.airborne || this.paused) return;
        this.airborne = true;
        this.vy = -SURF_JUMP.speed;
        playSound('boost');
    }

    update(ms) {
        if (!this.ship || this.paused || this.phase === 'over') return;
        const dt = ms / 1000;
        if (!this.still) {
            this.clock = (this.clock || 0) + dt;
            const pace = this.phase === 'fly' ? this.pace.drift : this.pace.drift * 0.25;   // the sea calms for the question
            this.drifting.forEach((p, i) => {
                p.x -= pace * [0.1, 0.18, 0.3][i] * dt;
                if (p.x < -60) p.x = this.w + 60;
            });
            this.paintSea(this.clock);
        }
        if (this.phase === 'fly') this.rideStep(ms, dt);
        if (this.phase === 'ask' && this.bonusLeft > 0) {
            this.bonusLeft = Math.max(0, this.bonusLeft - ms);
            this.bonusBar.setScale(this.bonusLeft / this.pace.bonusMs, 1);
        }
        if ((this.phase === 'fly' || this.phase === 'ask') && !this.airborne && !this.still) {
            this.ship.y = this.waterY + Math.sin((this.clock || 0) * 4) * 3;       // bobbing on the water
            this.ship.setRotation(Math.sin((this.clock || 0) * 2.5) * 0.06);
        }
        this.flame.setPosition(this.ship.x - 26, this.ship.y + 2);
        this.flame.emitting = !this.still && !this.airborne && (this.phase === 'fly' || this.phase === 'ask');
    }

    rideStep(ms, dt) {
        if (this.airborne) {
            this.vy += SURF_JUMP.gravity * dt;
            this.ship.y += this.vy * dt;
            this.ship.setRotation(Phaser.Math.Clamp(this.vy * 0.0006, -0.3, 0.3));
            if (this.ship.y >= this.waterY) {
                this.ship.y = this.waterY;
                this.airborne = false;
                this.vy = 0;
            }
        }
        this.flightLeft -= ms;
        this.starIn -= ms;
        this.stormIn -= ms;
        const arriving = this.flightLeft > (this.w / this.pace.drift) * 450;   // nothing so late that it meets the answers
        if (arriving && this.starIn <= 0) {
            this.starIn = this.pace.starGap;
            const high = Math.random() < 0.55;                                    // some fish need a jump
            this.flyer(Math.random() < 0.5 ? 'fish' : 'tropical_fish', high ? this.waterY - 95 : this.waterY - 16, 30);
        }
        if (arriving && this.pace.stormGap && this.stormIn <= 0) {
            this.stormIn = this.pace.stormGap * (0.8 + Math.random() * 0.5);
            this.flyer(Math.random() < 0.7 ? 'rock' : 'shark', this.waterY - 6, 44);
        }
        this.flyers.getChildren().slice().forEach(f => {
            f.x -= this.pace.drift * dt;
            if (f.kind !== 'rock' && f.kind !== 'shark') f.y += Math.sin((this.clock + f.x / 60) * 3) * 0.4;
            const near = Phaser.Math.Distance.Between(f.x, f.y, this.ship.x, this.ship.y - 18) < 36;
            if (near && !f.hit) this.touch(f);
            if (f.x < -40) f.destroy();
        });
        if (this.flightLeft <= 0) { this.flyers.clear(true, true); this.ask(); }
    }

    touch(f) {
        f.hit = true;
        if (f.kind === 'fish' || f.kind === 'tropical_fish') {
            this.stars += 1;
            this.award(1);
            playSound('star');
            this.sparks.emitParticleAt(f.x, f.y, 4);
            f.destroy();
        } else {
            this.award(-2);
            playSound('bump');
            this.floatText('-2', f.x + 20, f.y - 30, '#B42318');
            this.scene.tweens.add({ targets: this.ship, angle: { from: -18, to: 0 }, duration: 350, ease: 'Back.easeOut' });
            f.setAlpha(0.45);
        }
        this.showStatus();
    }

    // ---- Answering: the owl leaps from the wave onto the chosen card ----
    ask() {
        if (this.ship) { this.ship.y = this.waterY; this.airborne = false; this.ship.setRotation(0); }
        super.ask();
        if (this.right + (this.queue[0].again ? 1 : 0) < 2) {
            gameSay('Tap an answer to leap onto it. Or use the up and down arrows and Enter, or keys 1 to 4.');
        }
    }

    boost() {
        if (this.phase !== 'ask' || this.lane === null) return;
        this.phase = 'boost';
        const card = this.cards[this.lane];
        if (this.still) { this.land(card); return; }
        playSound('boost');
        this.airborne = true;
        const from = { x: this.ship.x, y: this.ship.y };
        const to = { x: this.rocketX + 30, y: card.y };
        const peak = Math.min(from.y, to.y) - 60;
        this.scene.tweens.addCounter({
            from: 0, to: 1, duration: 420, ease: 'Sine.easeInOut',
            onUpdate: (tw) => {
                const t = tw.getValue();
                this.ship.x = from.x + (to.x - from.x) * t;
                this.ship.y = (1 - t) * (1 - t) * from.y + 2 * (1 - t) * t * peak + t * t * to.y;   // an arc
            },
            onComplete: () => this.land(card),
        });
    }

    land(card) {
        super.land(card);
        // Back down onto the water after the answer is shown.
        if (!this.still && this.scene) {
            this.scene.tweens.add({
                targets: this.ship, y: this.waterY, duration: 600, delay: 350, ease: 'Bounce.easeOut',
                onComplete: () => { this.airborne = false; },
            });
        } else {
            this.airborne = false;
        }
    }

    advance() {
        if (this.phase !== 'told' || this.stopped) return;
        if (this.paused) { this.later(() => this.advance(), 400); return; }
        if (this.queue.length) { this.fly(); return; }
        this.phase = 'over';
        playSound('win');
        const fish = this.still ? '' : ` and caught ${this.stars} fish`;
        gameFinish(`The owl surfed all day! You scored ${this.score} points${fish}.`);
        this.stop();
    }

    onKey(e) {
        if (this.scene && this.phase === 'fly' && [' ', 'ArrowUp', 'w', 'W'].includes(e.key)
            && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) && !e.target.closest('button, a')) {
            e.preventDefault();
            this.jump();
            return;
        }
        super.onKey(e);
    }
}
