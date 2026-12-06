// Confetti only when the student is comfortable with movement: never with "less movement" on,
// the device's reduced-motion setting, or a sensory-sensitive learning profile.
window.celebrate = function (options) {
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
        || document.documentElement.classList.contains('reduce-motion')
        || (window.NEURO_PROFILE && window.NEURO_PROFILE.sensory_sensitive);
    if (!calm && typeof window.confetti === 'function') window.confetti(options);
};
