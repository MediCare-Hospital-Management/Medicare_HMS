/**
 * Enhance every password input with an accessible visibility toggle (eye icon).
 * Uses a <span> wrapper so inputs rendered via Django's {{ form.as_p }} remain valid HTML.
 */
(function () {
    'use strict';

    const EYE_ICON =
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
        '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/>' +
        '<circle cx="12" cy="12" r="3"/>' +
        '</svg>';

    const EYE_OFF_ICON =
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' +
        '<path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/>' +
        '<path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/>' +
        '<path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/>' +
        '<line x1="2" y1="2" x2="22" y2="22"/>' +
        '</svg>';

    function enhancePasswordField(input) {
        if (!input || input.dataset.passwordToggleReady === 'true' || input.closest('.password-field-wrap')) {
            return;
        }
        input.dataset.passwordToggleReady = 'true';

        const wrapper = document.createElement('span');
        wrapper.className = 'password-field-wrap';

        const parent = input.parentNode;
        if (!parent) {
            return;
        }
        parent.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        const toggleBtn = document.createElement('button');
        toggleBtn.type = 'button';
        toggleBtn.className = 'password-toggle-btn';
        if (input.id) {
            toggleBtn.setAttribute('aria-controls', input.id);
        }

        function setVisible(isVisible) {
            input.type = isVisible ? 'text' : 'password';
            toggleBtn.setAttribute('aria-pressed', isVisible ? 'true' : 'false');
            const label = isVisible ? 'Hide password' : 'Show password';
            toggleBtn.setAttribute('aria-label', label);
            toggleBtn.title = label;
            toggleBtn.innerHTML = isVisible ? EYE_OFF_ICON : EYE_ICON;
        }

        setVisible(false);

        toggleBtn.addEventListener('click', function () {
            setVisible(input.type === 'password');
        });

        if (input.form) {
            input.form.addEventListener('submit', function () {
                setVisible(false);
            });
            input.form.addEventListener('reset', function () {
                setVisible(false);
            });
        }

        wrapper.appendChild(toggleBtn);
    }

    function initPasswordToggles() {
        document.querySelectorAll('input[type="password"]').forEach(enhancePasswordField);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPasswordToggles);
    } else {
        initPasswordToggles();
    }
})();
