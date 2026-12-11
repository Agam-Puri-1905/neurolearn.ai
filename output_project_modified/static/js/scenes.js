// Picture lesson: short narrated scenes, words lit up as they are spoken, a tap question after every two scenes.
// Lively and balanced move on by themselves when a scene ends; calm always waits for "Next".
(function () {
    const page = document.querySelector('.scenes-page');
    if (!page) return;
    const chapterId = page.dataset.chapterId;
    const experience = page.dataset.experience;
    const pictureBase = page.dataset.pictureBase;
    const $ = (id) => document.getElementById(id);
    const audio = $('scene-audio');
    const panels = ['scene-loading', 'scene-error', 'scene-start', 'scene-view', 'scene-check', 'scene-done'];

    let scenes = [];
    let index = 0;
    let right = 0;
    let asked = 0;
    let paused = false;
    let words = [];
    let wordEnds = [];
    let afterAudio = null;

    function show(id) {
        panels.forEach((p) => { $(p).hidden = p !== id; });
        $('scene-controls').hidden = id !== 'scene-view';
    }

    // ---- Sound effects: soft tones made in the browser. Off in calm. ----
    let ctx = null;
    function tone(notes) {
        if (experience === 'calm') return;
        try {
            ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
            notes.forEach(([freq, start, length]) => {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'triangle';
                osc.frequency.value = freq;
                const t = ctx.currentTime + start;
                gain.gain.setValueAtTime(0.0001, t);
                gain.gain.exponentialRampToValueAtTime(0.18, t + 0.02);
                gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
                osc.connect(gain).connect(ctx.destination);
                osc.start(t);
                osc.stop(t + length + 0.05);
            });
        } catch (e) { /* no sound effects on this device; the words still show */ }
    }
    const sounds = {
        right: () => tone([[523, 0, 0.18], [659, 0.1, 0.18], [784, 0.2, 0.3]]),
        wrong: () => tone([[330, 0, 0.25], [294, 0.15, 0.3]]),
        next: () => tone([[440, 0, 0.12]]),
        done: () => tone([[523, 0, 0.2], [659, 0.15, 0.2], [784, 0.3, 0.2], [1047, 0.45, 0.45]]),
    };

    // ---- Loading ----
    async function load() {
        show('scene-loading');
        try {
            const reply = await fetch(`/api/scenes/${chapterId}`, { method: 'POST' });
            const data = await reply.json().catch(() => ({}));
            if (!reply.ok || !Array.isArray(data.scenes) || !data.scenes.length) {
                throw new Error(data.error || "The picture lesson isn't ready right now. You can read the full lesson instead.");
            }
            scenes = data.scenes;
            $('scene-total').textContent = scenes.length;
            drawProgress();
            show('scene-start');
            $('scene-begin').focus();
        } catch (error) {
            $('scene-error-text').textContent = navigator.onLine === false
                ? "You're offline. Check the internet connection, then try again."
                : error.message || "Something went wrong. Please try again.";
            show('scene-error');
        }
    }

    function drawProgress() {
        $('scene-progress').innerHTML = scenes.map((_, i) =>
            `<span class="${i < index ? 'done' : i === index ? 'now' : ''}"></span>`).join('');
        $('scene-count').textContent = index < scenes.length ? `Scene ${index + 1} of ${scenes.length}` : 'All scenes done';
    }

    // ---- One scene ----
    function playScene(i) {
        index = i;
        afterAudio = null;
        const scene = scenes[i];
        drawProgress();
        $('scene-stage').dataset.tint = String(i % 4);
        $('scene-pictures').innerHTML = '';
        scene.pictures.forEach((name) => {
            const img = document.createElement('img');
            img.src = `${pictureBase}${encodeURIComponent(name)}.svg`;
            img.alt = '';
            img.className = 'enter';
            $('scene-pictures').appendChild(img);
        });
        $('scene-heading').textContent = scene.heading;
        $('scene-heading').classList.remove('enter');
        void $('scene-heading').offsetWidth;
        $('scene-heading').classList.add('enter');

        words = scene.say.split(/\s+/);
        let total = 0;
        wordEnds = words.map((w) => (total += w.length + 1));
        wordEnds = wordEnds.map((n) => n / total);
        $('scene-caption').innerHTML = '';
        words.forEach((w) => {
            const span = document.createElement('span');
            span.className = 'w ahead';
            span.textContent = w;
            $('scene-caption').append(span, ' ');
        });

        show('scene-view');
        $('scene-back').disabled = i === 0;
        $('scene-voice-note').hidden = true;
        $('scene-heading').focus({ preventScroll: true });
        speak(`/api/scene-audio/${chapterId}/${i}`, () => sceneEnded());
        prefetch(i + 1);
    }

    function prefetch(i) {
        if (i < scenes.length) fetch(`/api/scene-audio/${chapterId}/${i}`).catch(() => {});
    }

    function speak(url, onEnd) {
        afterAudio = onEnd;
        paused = false;
        setPlayLabel();
        audio.src = url;
        audio.play().catch(() => voiceFailed());
    }

    function voiceFailed() {
        $('scene-voice-note').textContent = "The voice isn't working right now. Read the words, then press Next.";
        $('scene-voice-note').hidden = false;
        lightWords(1);
        afterAudio = null;
    }

    audio.addEventListener('error', () => { if (!$('scene-view').hidden) voiceFailed(); });
    audio.addEventListener('timeupdate', () => {
        if (!$('scene-view').hidden && audio.duration) lightWords(audio.currentTime / audio.duration);
    });
    audio.addEventListener('ended', () => {
        if (!$('scene-view').hidden) lightWords(1);
        const next = afterAudio;
        afterAudio = null;
        if (next) next();
    });

    function lightWords(fraction) {
        const spans = $('scene-caption').querySelectorAll('.w');
        const now = wordEnds.findIndex((end) => end >= fraction);
        spans.forEach((span, i) => {
            span.className = 'w ' + (fraction >= 1 || i < now ? 'said' : i === now ? 'now' : 'ahead');
        });
    }

    function sceneEnded() {
        if (scenes[index].check) return showCheck();
        if (experience === 'calm') return;  // calm waits for Next
        setTimeout(() => { if (!paused && !$('scene-view').hidden) goNext(); }, 900);
    }

    function goNext() {
        audio.pause();
        if (!$('scene-view').hidden && scenes[index].check && !scenes[index].answered) return showCheck();
        sounds.next();
        if (index + 1 < scenes.length) playScene(index + 1);
        else finish();
    }

    // ---- Tap question ----
    function showCheck() {
        const check = scenes[index].check;
        show('scene-check');
        $('check-question').textContent = check.question;
        $('check-feedback').hidden = true;
        $('check-owl').classList.remove('cheer');
        $('check-options').innerHTML = '';
        check.options.forEach((text, i) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'scene-option enter';
            button.textContent = text;
            button.addEventListener('click', () => answer(i));
            $('check-options').appendChild(button);
        });
        $('check-question').focus();
    }

    function answer(choice) {
        const scene = scenes[index];
        if (scene.answered) return;  // double taps count once
        scene.answered = true;
        const check = scene.check;
        const good = choice === check.answer;
        asked += 1;
        if (good) right += 1;
        const buttons = $('check-options').querySelectorAll('button');
        buttons.forEach((b, i) => {
            b.disabled = true;
            if (i === check.answer) { b.classList.add('right'); b.textContent = '✓ ' + check.options[i]; }
            else if (i === choice) { b.classList.add('wrong'); b.textContent = '✗ ' + check.options[i]; }
        });
        (good ? sounds.right : sounds.wrong)();
        if (good) {
            $('check-owl').classList.add('cheer');
            if (experience === 'lively' && window.celebrate) window.celebrate({ particleCount: 60, spread: 70, origin: { y: 0.6 } });
        }
        const feedback = $('check-feedback');
        feedback.innerHTML = '';
        const title = document.createElement('p');
        title.className = 'font-bold text-lg mb-1';
        title.textContent = good ? 'Yes, that’s right!' : `Not quite. The answer is “${check.options[check.answer]}”.`;
        feedback.appendChild(title);
        if (check.why) {
            const why = document.createElement('p');
            why.textContent = check.why;
            feedback.appendChild(why);
            audio.src = `/api/scene-audio/${chapterId}/${index}?part=why`;
            afterAudio = null;
            audio.play().catch(() => {});
        }
        const next = document.createElement('button');
        next.type = 'button';
        next.className = 'btn-primary px-6 py-3 mt-3';
        next.textContent = index + 1 < scenes.length ? 'Next scene' : 'Finish';
        next.addEventListener('click', () => {
            audio.pause();
            if (index + 1 < scenes.length) playScene(index + 1); else finish();
        });
        feedback.appendChild(next);
        feedback.hidden = false;
        next.focus();
    }

    // ---- End ----
    function finish() {
        index = scenes.length;
        drawProgress();
        show('scene-done');
        $('done-score').textContent = asked ? `You got ${right} of ${asked} questions right.` : '';
        sounds.done();
        if (experience !== 'calm' && window.celebrate) window.celebrate({ particleCount: 120, spread: 90, origin: { y: 0.6 } });
        $('done-heading').focus();
    }

    // ---- Controls ----
    function setPlayLabel() {
        $('scene-play').textContent = paused ? 'Play' : 'Pause';
        $('scene-play').setAttribute('aria-pressed', String(paused));
    }
    $('scene-play').addEventListener('click', () => {
        if (paused) {
            paused = false;
            if (audio.ended || !audio.src) playScene(index); else audio.play().catch(() => voiceFailed());
        } else {
            paused = true;
            audio.pause();
        }
        setPlayLabel();
    });
    $('scene-next').addEventListener('click', goNext);
    $('scene-back').addEventListener('click', () => { if (index > 0) { audio.pause(); playScene(index - 1); } });
    $('scene-begin').addEventListener('click', () => playScene(0));
    $('scene-retry').addEventListener('click', load);
    $('scene-again').addEventListener('click', () => {
        right = 0; asked = 0;
        scenes.forEach((s) => { delete s.answered; });
        playScene(0);
    });
    document.addEventListener('keydown', (event) => {
        if ($('scene-view').hidden || event.target.closest('input, textarea, select')) return;
        if (event.key === 'ArrowRight') goNext();
        if (event.key === 'ArrowLeft') $('scene-back').click();
    });

    load();
})();
