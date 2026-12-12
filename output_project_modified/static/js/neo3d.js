// Neo in 3D: a cartoon owl built from simple shapes with three.js (static/vendor/three, MIT licence).
// It replaces the flat drawing inside every .owl on the page and acts out the same moods the page already sets
// as classes (is-walking, is-talking, is-waving, is-cheering, is-thinking, is-pointing) and data-facing.
// Walking: feet step, the body sways and bobs, and he turns to the way he is going. Idle: he breathes, blinks
// and glances around, then looks back at the student. Calm: blinks and poses only, no idle movement.
// No WebGL, or Less movement: nothing happens here and the flat drawing stays.
import * as THREE from '../vendor/three/three.module.min.js';

const root = document.documentElement;
const reduced = root.classList.contains('reduce-motion') || window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function webglWorks() {
    try {
        const probe = document.createElement('canvas');
        return !!(window.WebGLRenderingContext && (probe.getContext('webgl2') || probe.getContext('webgl')));
    } catch (error) {
        return false;
    }
}

const COLOURS = { coral: 0xFF6B4A, coralDark: 0xE0482B, cream: 0xFFF1DC, sun: 0xFFC93C, sunDark: 0xF2A516,
    teal: 0x14B8A6, ink: 0x1E2A4A, white: 0xFFFFFF, cheek: 0xFF9A8A };
const material = (colour, rough = 0.55) => new THREE.MeshStandardMaterial({ color: colour, roughness: rough, metalness: 0 });
const ball = (radius, colour, sx = 1, sy = 1, sz = 1) => {
    const mesh = new THREE.Mesh(new THREE.SphereGeometry(radius, 32, 24), material(colour));
    mesh.scale.set(sx, sy, sz);
    return mesh;
};

function buildOwl() {
    const owl = new THREE.Group();
    const body = new THREE.Group();          // everything above the feet: bobs and sways
    owl.add(body);

    body.add(ball(1, COLOURS.coral, 1, 1.12, 0.92));
    const belly = ball(0.72, COLOURS.cream, 1, 1.1, 0.6);
    belly.position.set(0, -0.22, 0.5);
    body.add(belly);
    // Feather marks on the belly: small dark-cream arcs
    for (const [x, y] of [[-0.22, -0.05], [0.22, -0.05], [-0.36, -0.38], [0, -0.38], [0.36, -0.38]]) {
        const mark = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.025, 8, 16, Math.PI), material(0xF2C9A0));
        mark.position.set(x, y, 0.93);
        mark.rotation.z = Math.PI;
        body.add(mark);
    }

    const head = new THREE.Group();          // turns, tilts and nods on its own
    head.position.set(0, 0.95, 0);
    body.add(head);
    head.add(ball(0.82, COLOURS.coral, 1.12, 0.92, 0.95));
    for (const side of [-1, 1]) {
        const tuft = new THREE.Mesh(new THREE.ConeGeometry(0.2, 0.55, 16), material(COLOURS.coralDark));
        tuft.position.set(side * 0.55, 0.72, -0.05);
        tuft.rotation.z = -side * 0.45;
        head.add(tuft);
        const disc = ball(0.38, COLOURS.cream, 1, 1, 0.45);
        disc.position.set(side * 0.36, 0.05, 0.62);
        head.add(disc);
        const cheek = ball(0.1, COLOURS.cheek, 1, 0.7, 0.4);
        cheek.position.set(side * 0.66, -0.28, 0.5);
        head.add(cheek);
    }

    const eyes = [];
    const lids = [];
    for (const side of [-1, 1]) {
        const eye = new THREE.Group();
        eye.position.set(side * 0.36, 0.05, 0.76);
        head.add(eye);
        eye.add(ball(0.25, COLOURS.white, 1, 1, 0.55));
        const pupil = new THREE.Group();
        pupil.add(ball(0.14, COLOURS.ink, 1, 1, 0.5));
        const shine = ball(0.045, COLOURS.white);
        shine.position.set(0.05, 0.06, 0.07);
        pupil.add(shine);
        pupil.position.set(0, 0, 0.1);
        eye.add(pupil);
        eyes.push(pupil);
        const lid = ball(0.27, COLOURS.coral, 1, 1, 0.62);
        lid.position.set(0, 0.06, 0.01);
        lid.scale.y = 0.001;
        eye.add(lid);
        lids.push(lid);
    }

    const beakTop = new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.3, 16), material(COLOURS.sun, 0.4));
    beakTop.rotation.x = Math.PI / 2 + 0.5;
    beakTop.position.set(0, -0.18, 0.86);
    head.add(beakTop);
    const jaw = new THREE.Group();           // opens when Neo talks
    jaw.position.set(0, -0.25, 0.8);
    const beakLow = new THREE.Mesh(new THREE.ConeGeometry(0.08, 0.16, 16), material(COLOURS.sunDark, 0.4));
    beakLow.rotation.x = Math.PI / 2 + 1;
    beakLow.position.set(0, -0.02, 0.05);
    jaw.add(beakLow);
    head.add(jaw);

    const wings = {};
    for (const side of [-1, 1]) {
        const shoulder = new THREE.Group();  // pivot at the top of the wing
        shoulder.position.set(side * 0.9, 0.3, 0);
        const wing = ball(0.32, COLOURS.coralDark, 0.55, 1.25, 0.8);
        wing.position.set(side * 0.05, -0.45, 0);
        shoulder.add(wing);
        const tip = ball(0.18, COLOURS.teal, 0.6, 1, 0.8);
        tip.position.set(side * 0.08, -0.62, 0.12);
        shoulder.add(tip);
        body.add(shoulder);
        wings[side] = shoulder;
    }

    const feet = {};
    for (const side of [-1, 1]) {
        const foot = new THREE.Group();
        foot.position.set(side * 0.38, -1.15, 0.2);
        for (const toe of [-0.12, 0, 0.12]) {
            const t = ball(0.09, COLOURS.sun, 1, 0.6, 2.1);
            t.position.set(toe, 0, 0.1);
            t.rotation.y = toe * 2;
            foot.add(t);
        }
        owl.add(foot);
        feet[side] = foot;
    }
    return { owl, body, head, eyes, lids, jaw, wings, feet };
}

class Neo3D {
    constructor(element) {
        this.element = element;
        this.calm = root.dataset.experience === 'calm';
        this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.canvas = this.renderer.domElement;
        this.canvas.setAttribute('aria-hidden', 'true');
        element.appendChild(this.canvas);
        element.classList.add('is-3d');

        this.scene = new THREE.Scene();
        this.camera = new THREE.PerspectiveCamera(28, 120 / 140, 0.1, 50);
        this.camera.position.set(0, 0.35, 8.6);
        this.camera.lookAt(0, 0.15, 0);
        this.scene.add(new THREE.HemisphereLight(0xFFFFFF, 0xF3D9C2, 1.6));
        const sun = new THREE.DirectionalLight(0xFFFFFF, 1.8);
        sun.position.set(2.5, 4, 5);
        this.scene.add(sun);

        this.parts = buildOwl();
        this.scene.add(this.parts.owl);
        // A soft shadow on the ground; it stays put when he hops, so he looks like he leaves the floor.
        this.shadow = new THREE.Mesh(new THREE.CircleGeometry(0.85, 32),
            new THREE.MeshBasicMaterial({ color: COLOURS.ink, transparent: true, opacity: 0.18, depthWrite: false }));
        this.shadow.rotation.x = -Math.PI / 2;
        this.shadow.position.y = -1.22;
        this.shadow.scale.set(1.1, 0.5, 1);
        this.scene.add(this.shadow);
        this.yaw = 0;
        this.nextBlink = 1 + Math.random() * 3;
        this.blinkAt = -1;
        this.glance = 0;
        this.nextGlance = 3 + Math.random() * 4;
        this.size = 0;
    }

    is(mood) { return this.element.classList.contains(`is-${mood}`); }

    fit() {
        const width = this.element.clientWidth;
        if (!width || width === this.size) return !!width;
        this.size = width;
        this.renderer.setSize(width, Math.round(width * 140 / 120), false);
        return true;
    }

    frame(t, dt) {
        if (!this.element.offsetParent || !this.fit()) return;   // hidden panel: nothing to draw
        const { owl, body, head, eyes, lids, jaw, wings, feet } = this.parts;
        const walking = this.is('walking');
        const pointing = this.is('pointing');
        const facing = this.element.dataset.facing === 'left' ? -1 : this.element.dataset.facing === 'right' ? 1 : 0;
        const ease = (from, to, rate) => from + (to - from) * Math.min(1, dt * rate);

        // Turn towards where he is going or what he points at; otherwise face the student.
        const targetYaw = walking ? facing * 1.1 : pointing ? facing * 0.55 : 0;
        this.yaw = ease(this.yaw, targetYaw, 7);
        owl.rotation.y = this.yaw;

        // Walking: waddle. Idle: breathe (not in calm).
        const step = t * 11;
        body.position.y = walking ? Math.abs(Math.sin(step)) * 0.12 : this.calm ? 0 : Math.sin(t * 2) * 0.025;
        body.rotation.z = walking ? Math.sin(step) * 0.09 : ease(body.rotation.z, 0, 8);
        for (const side of [-1, 1]) {
            const lift = walking ? Math.max(0, Math.sin(step + (side > 0 ? Math.PI : 0))) : 0;
            feet[side].position.y = -1.15 + lift * 0.18;
            feet[side].rotation.x = walking ? -lift * 0.5 : 0;
        }

        // Wings: point, wave, cheer, or rest (a little out while walking for balance).
        let left = 0.08, right = 0.08;
        if (walking) { left = 0.3 + Math.sin(step) * 0.12; right = 0.3 - Math.sin(step) * 0.12; }
        if (this.is('cheering')) { left = 2.3 + Math.sin(t * 14) * 0.25; right = 2.3 + Math.sin(t * 14) * 0.25; }
        if (this.is('waving')) right = 2.4 + Math.sin(t * 12) * 0.45;
        if (pointing && !walking) {
            if (facing >= 0) right = 2; else left = 2;   // up towards the picture
        }
        // Positive values lift a wing outwards; on the left side that is a negative turn.
        wings[-1].rotation.z = ease(wings[-1].rotation.z, -left, 12);
        wings[1].rotation.z = ease(wings[1].rotation.z, right, 12);

        // Head: hops with a cheer, tilts to think, nods while talking, glances around when idle.
        owl.position.y = this.is('cheering') ? Math.abs(Math.sin(t * 7)) * 0.35 : ease(owl.position.y, 0, 10);
        this.shadow.material.opacity = 0.18 - owl.position.y * 0.25;
        const talking = this.is('talking');
        jaw.rotation.x = talking ? (0.5 + 0.5 * Math.sin(t * 22)) * 0.5 : ease(jaw.rotation.x, 0, 14);
        if (!this.calm && !walking && !talking && !pointing && t > this.nextGlance) {
            this.glance = this.glance ? 0 : (Math.random() < 0.5 ? -1 : 1) * (0.35 + Math.random() * 0.25);
            this.nextGlance = t + (this.glance ? 1.2 : 3 + Math.random() * 4);
        }
        const look = walking || talking || pointing ? 0 : this.glance;
        head.rotation.y = ease(head.rotation.y, look - this.yaw * 0.5, 6);   // keeps his face towards the student
        head.rotation.z = ease(head.rotation.z, this.is('thinking') ? 0.25 : 0, 6);
        head.rotation.x = talking ? Math.sin(t * 5) * 0.05 : ease(head.rotation.x, 0, 6);
        eyes.forEach((pupil) => {
            pupil.position.x = ease(pupil.position.x, this.is('thinking') ? -0.06 : look * 0.12, 8);
            pupil.position.y = ease(pupil.position.y, this.is('thinking') ? 0.07 : 0, 8);
        });

        // Blink every few seconds.
        if (t > this.nextBlink) { this.blinkAt = t; this.nextBlink = t + 2 + Math.random() * 3.5; }
        const since = t - this.blinkAt;
        const shut = since >= 0 && since < 0.16 ? Math.sin((since / 0.16) * Math.PI) : 0;
        lids.forEach((lid) => { lid.scale.y = Math.max(0.001, shut); });

        this.renderer.render(this.scene, this.camera);
    }
}

function start() {
    if (reduced || !webglWorks()) return;
    const owls = [];
    document.querySelectorAll('.owl').forEach((element) => {
        try {
            owls.push(new Neo3D(element));
        } catch (error) {
            element.classList.remove('is-3d');   // this one stays flat
        }
    });
    if (!owls.length) return;
    root.classList.add('has-neo-3d');
    const clock = new THREE.Clock();
    let last = 0;
    function tick() {
        const t = clock.getElapsedTime();
        const dt = Math.min(0.05, t - last);
        last = t;
        owls.forEach((neo) => neo.frame(t, dt));
        requestAnimationFrame(tick);   // the browser stops this while the tab is hidden
    }
    requestAnimationFrame(tick);
}

start();
