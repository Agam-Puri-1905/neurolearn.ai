// Practice games built from real buttons and menus, not a drawing canvas, so they work the same
// with a mouse, a touch screen, a keyboard or a screen reader, and stay readable on a phone or a
// classroom screen. There is no clock: students move on when they press "Next".

const $ = (id) => document.getElementById(id);

function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
        if (key === 'class') node.className = value;
        else if (key === 'text') node.textContent = value;
        else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
        else node.setAttribute(key, value);
    });
    children.forEach(child => child && node.append(child));
    return node;
}

// Shared by every game on the page (arcade_games.js too).
function gameSay(text, good) {
    const box = $('game-feedback');
    box.textContent = text || '';
    box.hidden = !text;
    box.classList.toggle('bg-success-soft', good === true);
    box.classList.toggle('bg-error-soft', good === false);
    box.classList.toggle('bg-info-soft', good !== true && good !== false);
}

function gameFinish(message) {
    $('game-board').hidden = true;
    gameSay('');
    $('overlay-msg').textContent = message;
    $('game-overlay').hidden = false;
    $('overlay-title').focus();
    if (typeof celebrate === 'function') celebrate({ particleCount: 120, spread: 70, origin: { y: 0.6 } });
}

function shuffled(list) {
    const copy = [...list];
    for (let i = copy.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
}

class PracticeGame {
    constructor(board, type, items) {
        this.board = board;
        this.type = type;
        this.items = Array.isArray(items) ? items : [];
        const games = {
            true_false_blitz: () => this.trueFalse(),
            concept_connect: () => this.matching(this.items.map(it => ({ left: it.left, right: it.right }))),
            label_match: () => this.matching(this.items.map(it => ({ left: it.label, right: it.label }))),
            sequence_sort: () => this.ordering(),
            code_drop: () => this.choice(),
        };
        if (!this.items.length || !games[type]) {
            this.say("This game isn't ready for this chapter. You can go straight to the quiz.");
            return;
        }
        games[type]();
    }

    say(text, good) { gameSay(text, good); }

    finish() { gameFinish('You finished the practice game. Next, a short quiz.'); }

    stop() {}

    checkButton(label, onClick) {
        return el('button', { type: 'button', class: 'btn-primary px-8 py-3 mt-6', text: label, onclick: onClick });
    }

    // True or false: one statement at a time, with the explanation after each answer.
    trueFalse() {
        let index = 0;
        let streak = 0;
        const progress = el('p', { class: 'text-ink-2 mb-3' });
        const statement = el('p', { class: 'text-xl md:text-2xl font-heading font-semibold mb-6', id: 'tf-statement' });
        const yes = el('button', { type: 'button', class: 'quiz-option justify-center text-lg', text: 'True' });
        const no = el('button', { type: 'button', class: 'quiz-option justify-center text-lg', text: 'False' });
        const next = el('button', { type: 'button', class: 'btn-primary px-8 py-3 mt-6', text: 'Next' });
        next.hidden = true;
        const show = () => {
            const item = this.items[index];
            progress.textContent = `Statement ${index + 1} of ${this.items.length}` + (streak > 1 ? ` · ${streak} right in a row` : '');
            statement.textContent = item.statement;
            [yes, no].forEach(b => { b.disabled = false; b.classList.remove('is-correct', 'is-wrong'); });
            next.hidden = true;
            this.say('');
            yes.focus();
        };
        const answer = (choice) => {
            const item = this.items[index];
            const right = choice === item.answer;
            streak = right ? streak + 1 : 0;
            [yes, no].forEach(b => { b.disabled = true; });
            (choice ? yes : no).classList.add(right ? 'is-correct' : 'is-wrong');
            this.say(right ? `Right! ${item.explanation || ''}`.trim()
                : `Not quite. It's ${item.answer ? 'true' : 'false'}. ${item.explanation || 'Look back at the lesson for this one.'}`, right);
            next.textContent = index + 1 < this.items.length ? 'Next' : 'Finish';
            next.hidden = false;
            next.focus();
        };
        yes.addEventListener('click', () => answer(true));
        no.addEventListener('click', () => answer(false));
        next.addEventListener('click', () => {
            index += 1;
            if (index < this.items.length) show(); else this.finish();
        });
        this.board.append(progress, statement,
            el('div', { class: 'grid grid-cols-2 gap-3', role: 'group', 'aria-labelledby': 'tf-statement' }, yes, no), next);
        show();
    }

    // Matching: pick the right partner for each idea from a menu, then check.
    matching(pairs) {
        const answers = shuffled([...new Set(pairs.map(p => p.right))]);
        const rows = pairs.map((pair, i) => {
            const select = el('select', { id: `match-${i}`, class: 'field-input' },
                el('option', { value: '', text: 'Choose…' }),
                ...answers.map(a => el('option', { value: a, text: a })));
            const mark = el('span', { class: 'font-semibold', 'aria-live': 'polite' });
            select.addEventListener('change', () => { mark.textContent = ''; });
            return { pair, select, mark, node: el('div', { class: 'rounded-xl px-4 py-3 bg-surface mb-3' },
                el('label', { for: `match-${i}`, class: 'field-label', text: pair.left }), select, mark) };
        });
        rows.forEach(r => this.board.append(r.node));
        this.board.append(this.checkButton('Check my answers', () => {
            let right = 0;
            rows.forEach(r => {
                const ok = r.select.value === r.pair.right;
                right += ok;
                r.mark.textContent = r.select.value ? (ok ? '✓ Right' : '✗ Try another') : 'Choose an answer';
                r.mark.className = `font-semibold block mt-2 ${ok ? 'text-success' : 'text-error'}`;
            });
            if (right === rows.length) this.finish();
            else this.say(`${right} of ${rows.length} right. Change the ones marked "Try another", then check again.`);
        }));
    }

    // Ordering: move cards up or down, then check.
    ordering() {
        const correct = [...this.items].sort((a, b) => a.correct_position - b.correct_position);
        let order = shuffled(this.items);
        if (order.length > 1 && order.every((it, i) => it === correct[i])) order.reverse();
        const list = el('ol', { class: 'grid gap-3' });
        const draw = (focusIndex, focusDir) => {
            list.replaceChildren(...order.map((item, i) => {
                const move = (dir) => {
                    const j = i + dir;
                    [order[i], order[j]] = [order[j], order[i]];
                    draw(j, dir);
                    this.say(`Moved to place ${j + 1}.`);
                };
                const up = el('button', { type: 'button', class: 'btn-secondary px-3 py-2', 'aria-label': `Move "${item.text}" up`, onclick: () => move(-1) },
                    el('i', { class: 'fas fa-arrow-up', 'aria-hidden': 'true' }));
                const down = el('button', { type: 'button', class: 'btn-secondary px-3 py-2', 'aria-label': `Move "${item.text}" down`, onclick: () => move(1) },
                    el('i', { class: 'fas fa-arrow-down', 'aria-hidden': 'true' }));
                up.disabled = i === 0;
                down.disabled = i === order.length - 1;
                if (i === focusIndex) setTimeout(() => ((focusDir < 0 ? up : down).disabled ? (focusDir < 0 ? down : up) : (focusDir < 0 ? up : down)).focus());
                return el('li', { class: 'flex items-center gap-3 rounded-xl px-4 py-3 bg-surface' },
                    el('span', { class: 'font-bold font-heading w-6', text: `${i + 1}.` }),
                    el('span', { class: 'flex-1', text: item.text }), up, down);
            }));
        };
        draw();
        this.board.append(list, this.checkButton('Check my order', () => {
            const right = order.filter((it, i) => it === correct[i]).length;
            if (right === order.length) this.finish();
            else this.say(`${right} of ${order.length} are in the right place. Keep moving the cards, then check again.`, false);
        }));
    }

    // One question with a few answers to choose from.
    choice() {
        const item = this.items[0];
        const question = el('p', { class: 'text-xl font-heading font-semibold mb-6', id: 'choice-question', text: item.question });
        const group = el('div', { class: 'grid gap-3', role: 'group', 'aria-labelledby': 'choice-question' });
        (item.choices || []).forEach(option => {
            const btn = el('button', { type: 'button', class: 'quiz-option font-mono', text: option });
            btn.addEventListener('click', () => {
                group.querySelectorAll('button').forEach(b => b.classList.remove('is-wrong'));
                if (option === item.expected_code) {
                    btn.classList.add('is-correct');
                    this.finish();
                } else {
                    btn.classList.add('is-wrong');
                    this.say('Not quite. Look again and try another answer.', false);
                }
            });
            group.append(btn);
        });
        this.board.append(question, group);
    }
}
