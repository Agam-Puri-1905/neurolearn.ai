// Study Battle: read short facts, then answer questions against a computer player (NeuroBot).
// The server marks every answer; the browser never sees the right answer before choosing.

const CONFIG = window.BATTLE_CONFIG || {};
const $ = id => document.getElementById(id);

let roomCode = null;
let curriculum = null;
let roundIdx = 0;
let botName = 'NeuroBot';
let timer = null;
let poll = null;

function show(el, on) { $(el).hidden = !on; }
function setBotStatus(text) { $('bot-status').querySelector('span').textContent = text; }

async function postJSON(url, body) {
  const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Something went wrong. Please try again.');
  return data;
}

// ── Start ──
$('lobby-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const topic = document.querySelector('input[name="battle-topic"]:checked')?.value;
  const btn = $('btn-create-room');
  btn.disabled = true;
  show('create-error', false);
  try {
    const data = await postJSON('/api/battle/create-room', { topic });
    roomCode = data.roomCode;
    curriculum = data.curriculum;
    botName = data.botName;
    $('my-name').textContent = CONFIG.displayName || 'You';
    $('opp-name').textContent = botName;
    $('topic-label').textContent = data.topic;
    show('view-lobby', false);
    show('view-battle', true);
    poll = setInterval(refreshScores, 1500);
    showRound(0);
  } catch (err) {
    $('create-error').textContent = err instanceof TypeError ? "We couldn't reach NeuroLearn. Check your internet connection." : err.message;
    show('create-error', true);
    btn.disabled = false;
  }
});

async function refreshScores() {
  try {
    const res = await fetch('/api/battle/state/' + roomCode);
    if (!res.ok) return;
    const data = await res.json();
    if (Number($('opp-score').textContent) !== data.botScore) setBotStatus(`${botName} answered.`);
    $('opp-score').textContent = data.botScore;
    $('my-score').textContent = data.playerScore;
  } catch (e) { /* offline for a moment: try again next time */ }
}

// ── Rounds ──
function totalRounds() { return curriculum.rounds.length + 1; }

function showRound(idx) {
  roundIdx = idx;
  stopTimer();
  if (idx > curriculum.rounds.length) { endBattle(); return; }
  const isFinal = idx === curriculum.rounds.length;
  const round = isFinal ? curriculum.finalChallenge : curriculum.rounds[idx];
  $('round-label').textContent = isFinal ? `Final question (${idx + 1} of ${totalRounds()})` : `Round ${idx + 1} of ${totalRounds()}`;
  if (!isFinal && round.type === 'learn') showLearn(round); else showQuiz(round, idx);
  $('round-label').focus?.();
}

function showLearn(round) {
  show('quiz-card', false);
  show('learn-card', true);
  $('learn-title').textContent = round.title || '';
  $('learn-content').textContent = round.content || '';
  $('learn-funfact').textContent = round.funFact || '';
  show('learn-funfact', Boolean(round.funFact));
  setBotStatus(`${botName} is reading too.`);
  $('btn-ready').onclick = () => showRound(roundIdx + 1);
  $('btn-ready').focus();
}

function showQuiz(round, idx) {
  show('learn-card', false);
  show('quiz-card', true);
  show('quiz-result', false);
  show('btn-next', false);
  $('quiz-question').textContent = round.question || '';
  const grid = $('quiz-options');
  grid.innerHTML = '';
  (round.options || []).forEach(option => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'quiz-option';
    btn.dataset.letter = option[0];
    btn.textContent = option;
    btn.onclick = () => answer(idx, option[0]);
    grid.appendChild(btn);
  });
  setBotStatus(`${botName} is thinking…`);
  postJSON('/api/battle/start-round', { roomCode, roundIndex: idx }).catch(() => {});
  if (CONFIG.timed) startTimer(idx);
  grid.querySelector('button')?.focus();
}

function startTimer(idx) {
  let left = 30;
  const el = $('battle-timer');
  el.hidden = false;
  el.textContent = `${left}s left`;
  timer = setInterval(() => {
    left -= 1;
    el.textContent = `${left}s left`;
    if (left <= 0) answer(idx, null);
  }, 1000);
}

function stopTimer() {
  if (timer) clearInterval(timer);
  timer = null;
  $('battle-timer').hidden = true;
}

async function answer(idx, letter) {
  stopTimer();
  const buttons = $('quiz-options').querySelectorAll('button');
  buttons.forEach(b => { b.disabled = true; });
  try {
    const result = await postJSON('/api/battle/answer/' + roomCode, { roundIndex: idx, answer: letter });
    buttons.forEach(b => {
      if (b.dataset.letter === result.correctAnswer) b.classList.add('is-correct');
      else if (b.dataset.letter === letter) b.classList.add('is-wrong');
    });
    $('qr-text').textContent = result.correct ? `Right! +${result.earned} points.`
      : (letter ? `Not quite. The answer was ${result.correctAnswer}.` : `Time's up. The answer was ${result.correctAnswer}.`);
    $('qr-expl').textContent = result.explanation || '';
    $('my-score').textContent = result.playerScore;
  } catch (err) {
    $('qr-text').textContent = err instanceof TypeError ? "We couldn't reach NeuroLearn, so this answer wasn't counted." : err.message;
    $('qr-expl').textContent = '';
  }
  show('quiz-result', true);
  show('btn-next', true);
  $('btn-next').textContent = idx >= curriculum.rounds.length ? 'See the result' : 'Next';
  $('btn-next').onclick = () => showRound(idx + 1);
  $('btn-next').focus();
}

// ── End ──
async function endBattle() {
  clearInterval(poll);
  await refreshScores();
  postJSON('/api/battle/end', { roomCode }).catch(() => {});
  const me = Number($('my-score').textContent);
  const bot = Number($('opp-score').textContent);
  show('learn-card', false);
  show('quiz-card', false);
  setBotStatus(me === bot ? 'Good game!' : (me > bot ? `${botName} says: well played!` : `${botName} says: good game, try again?`));
  $('result-title').textContent = me === bot ? "It's a tie" : (me > bot ? 'You won!' : `${botName} won this time`);
  const scores = $('final-scores');
  scores.innerHTML = '';
  [[CONFIG.displayName || 'You', me], [botName, bot]].forEach(([name, points]) => {
    const box = document.createElement('div');
    box.className = 'rounded-xl px-4 py-3 bg-surface-2';
    const dt = document.createElement('dt'); dt.className = 'text-ink-2'; dt.textContent = name;
    const dd = document.createElement('dd'); dd.className = 'text-2xl font-bold font-heading'; dd.textContent = `${points} points`;
    box.append(dt, dd);
    scores.appendChild(box);
  });
  show('battle-results', true);
}
