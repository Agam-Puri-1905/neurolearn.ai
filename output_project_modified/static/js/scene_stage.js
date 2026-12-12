// The picture-lesson stage (styles in static/css/scene_stage.css). Each scene gets a painted background and
// up to three pictures in slots. On every spoken sentence the stage plays that sentence's "move" from the AI
// script: the picture in focus glows (and grows, shakes, spins or bounces), a short label appears, an arrow
// draws itself to the next thing, the camera glides towards it, and Neo walks over and points.
// Sentences without a move get one automatically (the next picture in turn), so every lesson animates.
// Calm: Neo stands still beside the picture and the camera never moves. Less movement: no walking either.
window.SceneStage = (function () {
    const SLOTS = { 1: [60], 2: [42, 75], 3: [35, 58, 81] };
    const ZOOM = { lively: 1.1, balanced: 1.04, calm: 1 };
    const $ = (id) => document.getElementById(id);
    let set, world, neo, experience, scene, items = {}, current = null, walkTimer = null, onArrive = () => {};

    function still() {
        return experience === 'calm' || document.documentElement.classList.contains('reduce-motion')
            || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }

    function init(options) {
        set = $('scene-set');
        world = $('set-world');
        neo = $('stage-owl');
        experience = options.experience;
        onArrive = options.onArrive || onArrive;
        window.addEventListener('resize', () => { if (current) place(current, true); });
    }

    // A new scene: background, pictures in their slots (only the first is showing), Neo waits off to the left.
    function setup(nextScene, pictureBase) {
        scene = nextScene;
        current = null;
        items = {};
        set.dataset.bg = scene.background || 'plain';
        $('set-arrows').innerHTML = '';
        const pictures = $('scene-pictures');
        pictures.innerHTML = '';
        const slots = SLOTS[scene.pictures.length] || SLOTS[3];
        scene.pictures.forEach((name, n) => {
            const item = document.createElement('div');
            item.className = 'set-item ' + (n === 0 ? 'is-in' : 'is-later');
            item.dataset.name = name;
            item.style.setProperty('--x', `${slots[n]}%`);
            const img = document.createElement('img');
            img.src = `${pictureBase}${encodeURIComponent(name)}.svg`;
            img.alt = '';
            item.appendChild(img);
            pictures.appendChild(item);
            items[name] = item;
        });
        world.style.setProperty('--cam-x', '0px');
        world.style.setProperty('--cam-s', '1');
        clearTimeout(walkTimer);
        neo.classList.remove('is-walking', 'is-pointing');
        neo.style.setProperty('--walk-ms', '0ms');
        neo.style.setProperty('--neo-x', still() ? `${neoSpot(items[scene.pictures[0]]).x}px` : `${-neo.offsetWidth * 1.4}px`);
        neo.dataset.facing = 'right';
        void neo.offsetWidth;
    }

    // What happens on sentence k: the AI's move, or the next picture in turn.
    function moveFor(k, count) {
        const own = (scene.moves || []).find((m) => m.sentence === k);
        if (own && items[own.focus]) return own;
        const n = scene.pictures.length;
        return { sentence: k, focus: scene.pictures[Math.min(k, n - 1)], auto: true, last: k === count - 1 };
    }

    function beat(k, count) {
        if (!scene) return;
        const move = moveFor(k, count);
        const focus = items[move.focus];
        const reveal = (item) => { if (item && item.classList.contains('is-later')) item.classList.replace('is-later', 'is-in'); };
        reveal(focus);
        if (k === count - 1) Object.values(items).forEach(reveal);   // nothing is left hidden by the end
        Object.values(items).forEach((item) => item.classList.remove('is-focus', 'do-grow', 'do-shake', 'do-spin', 'do-bounce'));
        void focus.offsetWidth;
        focus.classList.add('is-focus');
        if (move.action) focus.classList.add(`do-${move.action}`);
        if (move.label && !focus.querySelector('.set-label')) {
            const label = document.createElement('span');
            label.className = 'set-label';
            label.textContent = move.label;
            focus.appendChild(label);
        }
        if (move.arrow_to && items[move.arrow_to]) {
            reveal(items[move.arrow_to]);
            arrow(focus, items[move.arrow_to]);
        }
        current = move.focus;
        place(move.focus, false);
    }

    function centre(item) {
        const pic = item.querySelector('img').offsetWidth || item.offsetWidth;
        return { x: item.offsetLeft + item.offsetWidth / 2, y: item.offsetTop + pic / 2, pic };
    }

    // Neo stands just left of the picture, facing it; if there is no room there, just right of it.
    function neoSpot(item) {
        const c = centre(item);
        const w = neo.offsetWidth;
        const left = c.x - c.pic / 2 - w * 0.85;
        return left >= 0 ? { x: left, facing: 'right' } : { x: c.x + c.pic / 2 - w * 0.15, facing: 'left' };
    }

    function place(name, instant) {
        const item = items[name];
        if (!item) return;
        const width = set.clientWidth;
        const c = centre(item);
        world.style.setProperty('--cam-x', `${((0.5 - c.x / width) * width * 0.25).toFixed(1)}px`);
        world.style.setProperty('--cam-s', String(ZOOM[experience] || 1));
        const spot = neoSpot(item);
        const from = parseFloat(neo.style.getPropertyValue('--neo-x')) || 0;
        const distance = Math.abs(spot.x - from);
        clearTimeout(walkTimer);
        neo.classList.remove('is-pointing');
        if (instant || still() || distance < 4) {
            neo.style.setProperty('--walk-ms', '0ms');
            neo.style.setProperty('--neo-x', `${spot.x}px`);
            neo.dataset.facing = spot.facing;
            arrive();
            return;
        }
        const ms = Math.round(Math.min(1600, Math.max(500, distance * 4)));
        neo.dataset.facing = spot.x > from ? 'right' : 'left';
        neo.style.setProperty('--walk-ms', `${ms}ms`);
        neo.style.setProperty('--neo-x', `${spot.x}px`);
        neo.classList.remove('is-talking');
        neo.classList.add('is-walking');
        walkTimer = setTimeout(() => {
            neo.classList.remove('is-walking');
            neo.dataset.facing = spot.facing;
            arrive();
        }, ms);
    }

    function arrive() {
        neo.classList.add('is-pointing');
        onArrive();
    }

    function arrow(fromItem, toItem) {
        const a = centre(fromItem);
        const b = centre(toItem);
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const gap = (a.pic + b.pic) * 0.32;
        const length = Math.max(12, Math.hypot(dx, dy) - gap * 2);
        const angle = Math.atan2(dy, dx);
        const line = document.createElement('span');
        line.className = 'set-arrow';
        line.style.left = `${a.x + Math.cos(angle) * gap}px`;
        line.style.top = `${a.y + Math.sin(angle) * gap - 3}px`;
        line.style.width = `${length}px`;
        line.style.setProperty('--a', `${angle}rad`);
        $('set-arrows').appendChild(line);
        void line.offsetWidth;
        line.classList.add('is-drawn');
    }

    function walking() { return neo && neo.classList.contains('is-walking'); }

    return { init, setup, beat, walking };
})();
