(() => {
    const cards = document.getElementById('lobby-cards');
    const empty = document.getElementById('lobby-empty');
    const search = document.getElementById('lobby-search');
    const openOnly = document.getElementById('lobby-open-only');
    const noPassword = document.getElementById('lobby-no-password');
    let lobbies = JSON.parse(document.getElementById('lobby-data').textContent);

    const el = (tag, attrs = {}, ...children) => {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(attrs)) {
            if (key === 'class') node.className = value;
            else node.setAttribute(key, value);
        }
        for (const child of children.flat()) {
            if (child !== null && child !== undefined && child !== false) {
                node.append(child instanceof Node ? child : String(child));
            }
        }
        return node;
    };

    const ago = (iso) => {
        const minutes = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
        if (minutes < 1) return 'just now';
        if (minutes < 60) return `${minutes} min ago`;
        const hours = Math.round(minutes / 60);
        return hours < 24 ? `${hours} h ago` : `${Math.round(hours / 24)} d ago`;
    };

    const card = (lobby) => {
        const full = lobby.max_players && lobby.players >= lobby.max_players;
        const stateChip = lobby.state === 'open'
            ? el('span', { class: full ? 'chip warn' : 'chip ok' }, full ? 'Full' : 'Open')
            : el('span', { class: lobby.state === 'generating' ? 'chip info spin' : 'chip' },
                lobby.state === 'generating' ? 'Generating' : 'Locked');
        const percent = lobby.with_yamls ? Math.round(100 * lobby.ready / lobby.with_yamls) : 0;
        const games = lobby.games.length
            ? `${lobby.games.length} game${lobby.games.length === 1 ? '' : 's'}: ${lobby.games.join(', ')}`
            : 'No YAMLs yet';
        return el('a', { class: 'lb-card', href: `/lobby/${lobby.id}` },
            el('div', { class: 'lb-card-title' },
                el('strong', {}, lobby.title),
                el('span', { class: 'muted small' }, `by ${lobby.host}`)),
            el('div', { class: 'chips' },
                stateChip,
                lobby.has_password ? el('span', { class: 'chip plain' }, '🔒 Password') : null,
                lobby.labels.map((label) => el('span', { class: 'chip plain' }, label))),
            el('div', { class: 'games' }, games),
            el('div', { class: 'lb-meter', title: `${lobby.ready} of ${lobby.with_yamls} players with a YAML ready` },
                el('span', { style: `width:${percent}%` })),
            el('div', { class: 'row small muted' },
                el('span', {}, `${lobby.players}${lobby.max_players ? `/${lobby.max_players}` : ''} players`),
                el('span', {}, '·'),
                el('span', {}, `${lobby.entries} YAML${lobby.entries === 1 ? '' : 's'}`),
                el('span', {}, '·'),
                el('span', {}, `${lobby.ready} ready`),
                el('span', { class: 'spacer' }),
                el('span', {}, ago(lobby.active_at))),
        );
    };

    const render = () => {
        const words = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        const shown = lobbies.filter((lobby) => {
            if (openOnly.checked && (lobby.state !== 'open' || (lobby.max_players && lobby.players >= lobby.max_players))) {
                return false;
            }
            if (noPassword.checked && lobby.has_password) return false;
            const text = [lobby.title, lobby.host, ...lobby.games, ...lobby.labels].join(' ').toLowerCase();
            return words.every((word) => text.includes(word));
        });
        cards.replaceChildren(...shown.map(card));
        empty.hidden = shown.length > 0;
        if (!shown.length && lobbies.length) {
            empty.textContent = 'No lobby matches your search.';
        }
    };

    const refresh = async () => {
        if (document.hidden) return;
        try {
            const response = await fetch('/api/lobbies', { headers: { Accept: 'application/json' } });
            if (response.ok) {
                lobbies = (await response.json()).lobbies;
                render();
            }
        } catch (error) {

        }
    };

    [search, openOnly, noPassword].forEach((input) => input.addEventListener('input', render));
    document.addEventListener('visibilitychange', refresh);
    setInterval(refresh, 20000);
    render();
})();
