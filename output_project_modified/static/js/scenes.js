// Picture lesson: short narrated scenes played like a cartoon. The owl walks on and talks with the voice,
// pictures pop in as the voice reaches them, words light up as they are spoken, and the owl pauses the lesson
// for a tap question after every two scenes (or earlier, if the webcam sees the student drifting off).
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
    let parts = [];
    let partSpans = [];   // [where the sentence starts, how much of the scene it is], as fractions
    let part = 0;
    let afterAudio = null;

    function show(id) {
        panels.forEach((p) => { $(p).hidden = p !== id; });
        if (id !== 'scene-view') clearTimeout(waitTimer);
        $('scene-controls').hidden = id !== 'scene-view';
    }

    // ---- Sound effects (tools/make_sounds.py). Off in calm. ----
    function effect(name) {
        if (experience === 'calm') return;
        const clip = new Audio(`${page.dataset.soundBase}${name}.wav`);
        clip.volume = 0.5;
        clip.play().catch(() => { /* no sound effects on this device; the words still show */ });
    }
    const sounds = { right: () => effect('right'), wrong: () => effect('wrong'), next: () => effect('star'), done: () => effect('win') };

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
            prefetch(partUrl(0, 0));   // the first sentence gets made while the student is on this screen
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
        // The first picture is there from the start; the others pop in as the voice reaches them (revealPictures).
        scene.pictures.forEach((name, n) => {
            const img = document.createElement('img');
            img.src = `${pictureBase}${encodeURIComponent(name)}.svg`;
            img.alt = '';
            img.className = n === 0 ? 'enter' : 'is-later';
            $('scene-pictures').appendChild(img);
        });
        sayOnStage('');
        owlWalksOn();
        const set = $('scene-set');
        set.classList.remove('is-rolling');
        void set.offsetWidth;
        set.classList.add('is-rolling');
        $('scene-heading').textContent = scene.heading;
        $('scene-heading').classList.remove('enter');
        void $('scene-heading').offsetWidth;
        $('scene-heading').classList.add('enter');

        // The voice comes one sentence at a time, so the first sentence plays while the rest is made.
        parts = Array.isArray(scene.parts) && scene.parts.length ? scene.parts : [scene.say];
        words = parts.join(' ').split(/\s+/).filter(Boolean);
        let total = 0;
        wordEnds = words.map((w) => (total += w.length + 1));
        wordEnds = wordEnds.map((n) => n / total);
        let before = 0;
        partSpans = parts.map((p) => {
            const size = p.split(/\s+/).filter(Boolean).reduce((n, w) => n + w.length + 1, 0) / total;
            const span = [before, size];
            before += size;
            return span;
        });
        $('scene-caption').innerHTML = '';
        words.forEach((w) => {
            const span = document.createElement('span');
            span.className = 'w ahead';
            span.textContent = w;
            $('scene-caption').append(span, ' ');
        });

        show('scene-view');
        $('scene-back').disabled = i === 0;
        $('scene-heading').focus({ preventScroll: true });
        holdWords();
        playPart(0);
    }

    function partUrl(sceneIndex, k) {
        return `/api/scene-audio/${chapterId}/${sceneIndex}?s=${k}`;
    }

    function playPart(k) {
        part = k;
        const sceneIndex = index;
        revealPictures(k);
        speak(partUrl(sceneIndex, k), () => (k + 1 < parts.length ? playPart(k + 1) : sceneEnded()));
        // Ask for the next sentence now, so it is ready when this one ends.
        if (k + 1 < parts.length) prefetch(partUrl(sceneIndex, k + 1));
        else if (sceneIndex + 1 < scenes.length) prefetch(partUrl(sceneIndex + 1, 0));
    }

    // ---- The owl and the pictures: what makes the scene feel like a cartoon ----
    const stageOwl = $('stage-owl');

    function owl(element, mood) {
        element.classList.remove('is-walking', 'is-talking', 'is-waving', 'is-cheering', 'is-thinking');
        if (mood) element.classList.add(`is-${mood}`);
    }

    // The owl walks on from the left at the start of each scene (lively and balanced); calm: it is just there.
    function owlWalksOn() {
        owl(stageOwl, '');
        if (experience === 'calm') { stageOwl.classList.remove('is-off'); return; }
        stageOwl.classList.add('is-off');
        void stageOwl.offsetWidth;
        stageOwl.classList.remove('is-off');
        owl(stageOwl, 'walking');
        setTimeout(() => { if (stageOwl.classList.contains('is-walking')) owl(stageOwl, audio.paused || paused ? '' : 'talking'); }, 700);
    }

    // Sentence k shows picture k (the first is already there). Pictures left over all show by the last sentence.
    function revealPictures(k) {
        const pictures = [...$('scene-pictures').querySelectorAll('img')];
        pictures.forEach((img, n) => {
            if ((n <= k || k === parts.length - 1) && img.classList.contains('is-later')) {
                img.classList.remove('is-later');
                img.classList.add('enter');
            }
        });
    }

    function sayOnStage(text) {
        $('stage-say').textContent = text;
        $('stage-say').hidden = !text;
    }

    function prefetch(url) {
        fetch(url).catch(() => { /* fetched again when it is needed */ });
    }

    function speak(url, onEnd) {
        afterAudio = onEnd;
        paused = false;
        setPlayLabel();
        audio.src = url;
        play();
    }

    // The words wait for the voice, so reading and listening start together. If the voice takes more
    // than a few seconds, the words show anyway and the voice joins in when it is ready.
    const VOICE_WAIT_MS = 4000;
    let waitTimer = null;
    function holdWords() {
        clearTimeout(waitTimer);
        $('scene-caption').classList.add('is-waiting');
        voiceNote('Getting the voice ready…');
        waitTimer = setTimeout(() => {
            showWords();
            voiceNote('The voice is taking a little longer. Start reading; it will join in.');
        }, VOICE_WAIT_MS);
    }
    function showWords() {
        clearTimeout(waitTimer);
        $('scene-caption').classList.remove('is-waiting');
    }

    // Moving on before a clip has started also rejects play(); that is not a broken voice.
    function play() {
        audio.play().catch((error) => { if (error.name !== 'AbortError') voiceFailed(); });
    }

    function voiceNote(text) {
        $('scene-voice-note').textContent = text;
        $('scene-voice-note').hidden = !text;
    }

    function voiceFailed() {
        showWords();
        voiceNote("The voice isn't working right now. Read the words, then press Next.");
        lightWords(1);
        afterAudio = null;
    }

    audio.addEventListener('error', () => { if (!$('scene-view').hidden) voiceFailed(); });
    audio.addEventListener('playing', () => {
        showWords();
        voiceNote('');
        if (!$('scene-view').hidden && !stageOwl.classList.contains('is-walking')) owl(stageOwl, 'talking');
    });
    // The owl's beak only moves while the voice is actually speaking.
    ['pause', 'ended', 'waiting'].forEach((name) => audio.addEventListener(name, () => {
        if (stageOwl.classList.contains('is-talking')) owl(stageOwl, '');
    }));
    audio.addEventListener('timeupdate', () => {
        if ($('scene-view').hidden || !audio.duration || !partSpans[part]) return;
        const [start, size] = partSpans[part];
        lightWords(start + size * (audio.currentTime / audio.duration));
    });
    audio.addEventListener('ended', () => {
        if (!$('scene-view').hidden && partSpans[part]) lightWords(partSpans[part][0] + partSpans[part][1]);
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
        if (scenes[index].check && !scenes[index].answered) return showCheck();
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
    let earlyCheck = false;   // asked before the scene finished (the owl stepped in); afterwards the scene goes on
    function showCheck(intro, early = false) {
        earlyCheck = early;
        const check = scenes[index].check;
        audio.pause();
        show('scene-check');
        $('check-intro').textContent = intro || 'Pause! Quick question.';
        $('check-question').textContent = check.question;
        $('check-feedback').hidden = true;
        owl($('check-owl'), 'waving');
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
        owl($('check-owl'), good ? 'cheering' : 'thinking');
        $('check-intro').textContent = good ? 'Brilliant!' : "Let's look at that again.";
        if (good) {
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
        next.textContent = earlyCheck ? 'Back to the scene' : index + 1 < scenes.length ? 'Next scene' : 'Finish';
        next.addEventListener('click', () => {
            audio.pause();
            if (earlyCheck) { earlyCheck = false; show('scene-view'); playPart(part); return; }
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
        owl($('done-owl'), 'cheering');
        if (experience !== 'calm' && window.celebrate) window.celebrate({ particleCount: 120, spread: 90, origin: { y: 0.6 } });
        $('done-heading').focus();
    }

    // ---- Controls ----
    function setPlayLabel() {
        $('scene-play').textContent = paused ? 'Play' : 'Pause';
        $('scene-play').setAttribute('aria-pressed', String(paused));
        page.classList.toggle('is-paused', paused);   // stops the bobbing pictures and the slow zoom too
    }
    $('scene-play').addEventListener('click', () => {
        if (paused) {
            paused = false;
            sayOnStage('');
            if (audio.ended || !audio.src) playScene(index); else play();
        } else {
            paused = true;
            audio.pause();
            owl(stageOwl, '');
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

    // The webcam, when a parent allowed it (the page only includes the camera box then).
    // It shows the student's own picture and records a mood word every 10 seconds; video never leaves the device.
    // When the camera has read the same "not with it" mood for 30 seconds, the owl steps in, at most once a scene:
    // bored or distracted: it pauses and asks this scene's question now (or asks "Still with me?");
    // stressed or anxious: it only reassures, and nothing stops.
    let nudgedScene = -1;
    function nudge(mood) {
        if ($('scene-view').hidden || nudgedScene === index) return;
        nudgedScene = index;
        if (mood === 'stressed' || mood === 'anxious') {
            sayOnStage("Take your time. There's no rush.");
            return;
        }
        const check = scenes[index].check;
        if (check && !scenes[index].answered) { showCheck('Still with me? Quick question!', true); return; }
        paused = true;
        audio.pause();
        setPlayLabel();
        sayOnStage('Still with me? Press Play when you’re ready.');
        owl(stageOwl, 'waving');
    }
    window.neuroNudge = nudge;   // for tests

    if ($('emotion-detector-container') && window.EmotionDetector && window.faceapi) {
        new window.EmotionDetector({ chapterId, onStateChange: (mood) => nudge(mood) }).init('#emotion-detector-container');
    }

    load();
})();
