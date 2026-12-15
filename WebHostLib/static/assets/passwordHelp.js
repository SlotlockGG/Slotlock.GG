(() => {
    const SEEN_KEY = 'slotlock-password-help-seen';

    const init = () => {
        const dialog = document.getElementById('password-help');
        if (!dialog) return;
        const quiz = document.getElementById('password-help-quiz');
        const options = quiz.querySelector('.pw-help-quiz-options');
        const message = quiz.querySelector('.pw-help-quiz-msg');
        const okButton = dialog.querySelector('.pw-help-ok');

        const isSeen = () => {
            try { return localStorage.getItem(SEEN_KEY) === '1'; } catch (e) { return true; }
        };
        let required = false;

        const setRequired = (value) => {
            required = value;
            dialog.classList.toggle('is-required', value);
            okButton.disabled = value;
        };

        const resetQuiz = () => {
            const buttons = [...options.children];
            buttons.forEach((button) => button.classList.remove('is-right', 'is-wrong'));
            for (let i = buttons.length - 1; i > 0; i--) {
                const j = Math.floor(Math.random() * (i + 1));
                [buttons[i], buttons[j]] = [buttons[j], buttons[i]];
            }
            buttons.forEach((button) => options.appendChild(button));
            message.textContent = '';
            message.className = 'pw-help-quiz-msg';
        };

        const open = () => {
            const seen = isSeen();
            quiz.hidden = seen;
            setRequired(!seen);
            if (!seen) resetQuiz();
            if (!dialog.open) dialog.showModal();
        };
        const close = () => {
            if (required) return;
            dialog.close();
        };

        options.addEventListener('click', (event) => {
            const button = event.target.closest('button');
            if (!button || !required) return;
            [...options.children].forEach((b) => b.classList.remove('is-wrong'));
            if (button.dataset.answer === 'right') {
                button.classList.add('is-right');
                message.textContent = 'Correct! You can close this now.';
                message.className = 'pw-help-quiz-msg is-right';
                try { localStorage.setItem(SEEN_KEY, '1'); } catch (e) {}
                setRequired(false);
                okButton.focus();
            } else {
                void button.offsetWidth;
                button.classList.add('is-wrong');
                message.textContent = 'Not quite. Read step 1 again.';
                message.className = 'pw-help-quiz-msg is-wrong';
            }
        });

        dialog.addEventListener('cancel', (event) => {
            if (required) event.preventDefault();
        });
        dialog.addEventListener('close', () => {
            if (required) setTimeout(() => { if (!dialog.open) dialog.showModal(); }, 0);
        });
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) close();
        });
        dialog.querySelectorAll('[data-close-password-help]').forEach((button) => button.addEventListener('click', close));
        document.querySelectorAll('[data-open-password-help]').forEach((button) => button.addEventListener('click', (event) => {
            event.preventDefault();
            open();
        }));

        if (!isSeen()) setTimeout(open, 600);
    };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();
