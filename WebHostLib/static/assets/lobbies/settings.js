window.LobbySettings = (() => {
    const fields = (root) => [...root.querySelectorAll('[data-setting]')];

    const get = (object, path) => path.split('.').reduce((value, key) => (value == null ? value : value[key]), object);

    const set = (object, path, value) => {
        const keys = path.split('.');
        let target = object;
        keys.slice(0, -1).forEach((key) => {
            target[key] = target[key] || {};
            target = target[key];
        });
        target[keys[keys.length - 1]] = value;
    };

    const fill = (root, settings) => {
        for (const field of fields(root)) {
            const value = get(settings, field.dataset.setting);
            if (field.dataset.listValue !== undefined) {
                field.checked = Array.isArray(value) && value.includes(field.dataset.listValue);
            } else if (field.type === 'checkbox') {
                field.checked = Boolean(value);
            } else if (typeof value === 'boolean') {

                field.value = '';
                field.placeholder = value ? '(set by the host)' : '';
            } else {
                field.value = value ?? '';
            }
        }
        sync(root);
    };

    const read = (root) => {
        const settings = {};
        for (const field of fields(root)) {
            const path = field.dataset.setting;
            if (field.dataset.listValue !== undefined) {
                const list = get(settings, path) || [];
                if (field.checked) list.push(field.dataset.listValue);
                set(settings, path, list);
            } else if (field.type === 'checkbox') {
                set(settings, path, field.checked);
            } else if (field.type === 'number' || field.dataset.number !== undefined) {
                set(settings, path, Number(field.value || 0));
            } else {
                set(settings, path, field.value);
            }
        }
        return settings;
    };

    const sync = (root) => {
        const field = (path) => root.querySelector(`[data-setting="${path}"]`);
        const afterDark = field('after_dark');
        const nsfw = field('nsfw');
        if (afterDark && nsfw) {
            nsfw.disabled = !afterDark.checked;
            if (!afterDark.checked) nsfw.checked = false;
        }
        const slotlock = field('extra.slotlock');
        if (slotlock) {
            ['extra.slotlock_unlocked', 'extra.slotlock_copies'].forEach((path) => {
                field(path).disabled = !slotlock.checked;
            });
        }
        const race = field('generator.race');
        if (race) {
            const spoiler = field('generator.spoiler');
            const cheat = field('server.item_cheat');
            const remaining = field('server.remaining_mode');
            if (race.checked) {
                spoiler.value = '0';
                cheat.checked = false;
                remaining.value = 'disabled';
            }
            spoiler.disabled = cheat.disabled = remaining.disabled = race.checked;
        }
    };

    const watch = (root) => root.addEventListener('change', () => sync(root));

    return { fill, read, watch, sync };
})();
