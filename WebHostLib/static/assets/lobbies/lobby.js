(() => {
    const $ = (id) => document.getElementById(id);
    const root = $('lobby');
    let snap = JSON.parse($('lobby-snapshot').textContent);
    const lobbyId = snap.id;
    const base = `/api/lobbies/${lobbyId}`;
    let unreadChat = 0;
    let lastChatId = Math.max(0, ...(snap.chat || []).map((message) => message.id));

    const el = (tag, attrs = {}, ...children) => {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(attrs)) {
            if (value === null || value === undefined || value === false) continue;
            if (key === 'class') node.className = value;
            else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
            else if (key === 'style' && typeof value === 'object') {
                for (const [name, setting] of Object.entries(value)) {
                    if (name.startsWith('--')) node.style.setProperty(name, setting);
                    else node.style[name] = setting;
                }
            }
            else node.setAttribute(key, value === true ? '' : value);
        }
        for (const child of children.flat(Infinity)) {
            if (child !== null && child !== undefined && child !== false) {
                node.append(child instanceof Node ? child : String(child));
            }
        }
        return node;
    };

    const put = (node, ...children) => node.replaceChildren(
        ...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));

    const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;
    const time = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const colour = (text) => {
        let hash = 0;
        for (const char of text) hash = (hash * 31 + char.codePointAt(0)) | 0;
        return `hsl(${Math.abs(hash) % 360} 65% 62%)`;
    };

    let toastTimer = null;
    const toast = (message, bad = false) => {
        document.querySelector('.lb-toast')?.remove();
        const node = el('div', { class: `lb-toast${bad ? ' bad' : ''}`, role: 'status' }, message);
        document.body.append(node);
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => node.remove(), bad ? 6000 : 3000);
    };

    const call = async (method, path, data, { quiet = false } = {}) => {
        const options = { method, headers: { 'X-Lobby': '1', Accept: 'application/json' } };
        if (data instanceof FormData) {
            options.body = data;
        } else if (data !== undefined) {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(data);
        }
        let response;
        try {
            response = await fetch(base + path, options);
        } catch (error) {
            toast('The website could not be reached. Check your connection.', true);
            return { error: 'offline' };
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) {
            const message = body.error || (response.status === 413 ? 'That file is too large.'
                : response.status === 429 ? 'Slow down a little and try again.' : `The website answered ${response.status}.`);
            if (!quiet) toast(message, true);
            return { error: message, status: response.status };
        }
        if (body && body.revision !== undefined) update(body);
        return body;
    };

    const update = (next) => {
        if (next.revision < snap.revision && next.id === snap.id && !next.locked_out) return;
        snap = next;
        render();
    };

    const refresh = async () => {
        try {
            const response = await fetch(base, { headers: { Accept: 'application/json' } });
            if (response.ok) update(await response.json());
        } catch (error) {

        }
    };

    const dialog = {
        open(node) {
            if (typeof node.showModal === 'function') node.showModal();
            else node.setAttribute('open', '');
        },
        text(title, text) {
            $('text-dialog-title').textContent = title;
            $('text-dialog-body').textContent = text;
            this.open($('text-dialog'));
        },
        confirm(title, body, ok) {
            return new Promise((resolve) => {
                const node = $('confirm-dialog');
                $('confirm-title').textContent = title;
                put($('confirm-body'), body);
                $('confirm-ok').textContent = ok;
                node.returnValue = '';
                node.addEventListener('close', () => resolve(node.returnValue === 'ok'), { once: true });
                this.open(node);
            });
        },
    };

    const me = () => snap.me;
    const isHost = () => Boolean(snap.me && snap.me.is_host);
    const editable = () => snap.state === 'open';
    const memberName = (id) => (snap.members || []).find((member) => member.id === id)?.name || 'someone';

    const render = () => {
        document.title = `${snap.title} · Lobby · Slotlock.GG`;
        $('lobby-title').textContent = snap.title;
        renderChips();
        renderAccess();
        if (snap.locked_out) return;
        renderReadiness();
        renderPlayers();
        renderAdd();
        renderWorlds();
        renderChat();
        renderSettings();
    };

    const stateChip = () => ({
        open: el('span', { class: 'chip ok' }, 'Open'),
        locked: el('span', { class: 'chip warn' }, 'Locked'),
        generating: el('span', { class: 'chip info spin' }, 'Generating'),
        done: el('span', { class: 'chip info' }, 'Game ready'),
        closed: el('span', { class: 'chip' }, 'Closed'),
    }[snap.state]);

    const renderChips = () => {
        put($('lobby-chips'),
            stateChip(),
            snap.has_password ? el('span', { class: 'chip plain' }, '🔒 Password') : null,
            snap.listed ? null : el('span', { class: 'chip plain' }, 'Unlisted'),
            (snap.labels || []).map((label) => el('span', { class: 'chip plain' }, label)),
        );
    };

    const renderAccess = () => {
        const member = Boolean(me());
        $('lobby-banned').hidden = !snap.banned;
        const canJoin = !member && !snap.banned && snap.state === 'open';
        $('lobby-join').hidden = !canJoin;
        $('lobby-closed-to-new').hidden = !(snap.locked_out && !snap.banned && snap.state !== 'open');
        $('join-password').hidden = !snap.has_password;
        $('join-password').querySelector('input').required = Boolean(canJoin && snap.has_password);
        const adult = canJoin ? snap.adult : null;
        $('join-adult').hidden = !adult;
        $('join-adult-check').hidden = !adult;
        $('join-adult-check').querySelector('input').required = Boolean(adult);
        $('join-adult-kind').textContent = adult || '';
        $('lobby-main').hidden = Boolean(snap.locked_out);
        $('lobby-tabs').hidden = Boolean(snap.locked_out);
        $('leave-lobby').hidden = !member || isHost() || snap.state === 'generating';
        $('download-yamls').hidden = Boolean(snap.locked_out) || !(snap.entries || []).length;
        $('download-yamls').href = `${base}/yamls.zip`;
        const joinForm = $('join-form');
        if (canJoin && !joinForm.elements.name.value) {
            joinForm.elements.name.value = localStorage.getItem('lobbyName') || '';
        }
    };

    const renderReadiness = () => {
        const box = $('readiness');
        const report = snap.readiness;
        const generation = snap.generation;
        if (snap.state === 'done' && generation.room) {
            put(box, el('div', { class: 'lb-done-banner' },
                el('div', {},
                    el('strong', {}, '🎉 The game is ready'),
                    el('p', { class: 'muted' }, 'Open the room to see the server address and your slot.')),
                el('div', { class: 'row' },
                    generation.seed ? el('a', { class: 'lb-button', href: generation.seed }, 'Seed') : null,
                    el('a', { class: 'lb-button primary big', href: generation.room }, 'Open the room'))));
            return;
        }
        if (snap.state === 'closed') {
            put(box, el('div', {}, el('strong', {}, 'This lobby is closed.'),
                generation.room ? el('p', {}, el('a', { href: generation.room }, 'Its room still works.')) : null,
                isHost() ? el('p', { class: 'muted' }, 'You can reopen it in the Lobby panel.') : null));
            return;
        }
        const players = report.players;
        const percent = players ? Math.round(100 * report.ready / players) : 0;
        const items = [];
        if (generation.error) {
            items.push(el('li', { class: 'bad' }, `Last generation failed: ${generation.error} `,
                generation.has_log ? el('a', { href: '#', onclick: (event) => {
                    event.preventDefault();
                    showLog('Generation log', `${base}/generation-log`);
                } }, 'log') : null));
        }
        report.blockers.forEach((text) => items.push(el('li', { class: 'bad' }, text)));
        report.warnings.forEach((text) => items.push(el('li', { class: 'warn' }, text)));
        if (!items.length) items.push(el('li', { class: 'ok' }, 'Everyone is ready.'));

        let actions = null;
        if (snap.state === 'generating') {
            actions = el('div', { class: 'lb-ready-actions' },
                el('span', { class: 'chip info spin' }, 'Generating…'),
                isHost() ? el('button', { type: 'button', onclick: () => call('POST', '/cancel') }, 'Cancel') : null);
        } else if (isHost()) {
            actions = el('div', { class: 'lb-ready-actions' },
                el('button', { type: 'button', class: 'primary big', disabled: !report.can_generate,
                    title: report.can_generate ? '' : 'Fix the problems on the left first',
                    onclick: generate }, 'Generate'));
        }
        put(box, el('div', { class: 'lb-ready' },
            el('div', { class: 'lb-ring', style: { '--p': percent }, title: `${percent}% ready` },
                el('div', {}, `${report.ready}/${players}`)),
            el('div', {},
                el('h2', {}, players ? `${report.ready} of ${plural(players, 'player')} ready · ${plural(report.entries, 'YAML')}`
                    : 'Waiting for YAMLs'),
                el('ul', {}, items)),
            actions));
    };

    const generate = async () => {
        let result = await call('POST', '/generate', {}, { quiet: true });
        if (result.status === 428) {
            const ok = await dialog.confirm('Generate anyway?',
                el('ul', {}, snap.readiness.warnings.map((text) => el('li', {}, text))), 'Generate');
            if (!ok) return;
            result = await call('POST', '/generate', { confirm: true }, { quiet: true });
        }
        if (result.error) toast(result.error, true);
    };

    const checkChip = (entry) => {
        const check = entry.check;
        if (!check || !snap.readiness.checks) return null;
        const chip = {
            queued: ['chip', 'Test queued'],
            running: ['chip info spin', 'Testing…'],
            passed: ['chip ok', 'Test passed'],
            failed: ['chip bad', 'Test failed'],
            waiting: ['chip warn', 'Needs APWorld'],
        }[check.state];
        if (!chip) return null;
        const clickable = check.state === 'failed' || check.state === 'passed';
        return el(clickable ? 'button' : 'span', {
            class: `${chip[0]}${clickable ? ' ghost' : ''}`, type: clickable ? 'button' : null,
            title: check.message || (clickable ? 'Show the test log' : null),
            onclick: clickable ? () => showLog(`Test of ${entry.slot_name}`, `${base}/entries/${entry.id}/log`) : null,
        }, chip[1]);
    };

    const memberChip = (member) => ({
        ready: el('span', { class: 'chip ok' }, 'Ready'),
        'not-ready': el('span', { class: 'chip warn' }, 'Not ready'),
        blocked: el('span', { class: 'chip bad' }, 'Needs attention'),
        'no-yaml': el('span', { class: 'chip' }, 'No YAML'),
    }[member.status]);

    const renderPlayers = () => {
        const members = snap.members || [];
        $('players-count').textContent = `(${members.length}${snap.settings.max_players ? `/${snap.settings.max_players}` : ''})`;
        const entriesByMember = new Map();
        (snap.entries || []).forEach((entry) => {
            if (!entriesByMember.has(entry.member_id)) entriesByMember.set(entry.member_id, []);
            entriesByMember.get(entry.member_id).push(entry);
        });
        put($('players-list'), ...members.map((member) => {
            const entries = entriesByMember.get(member.id) || [];
            const canKick = isHost() && !member.is_host && snap.state !== 'generating';
            return el('div', { class: 'lb-player' },
                el('div', { class: 'lb-player-head' },
                    el('span', { class: `lb-avatar${member.online ? ' online' : ''}`, style: { background: colour(member.name) },
                        title: member.online ? 'Online' : 'Away' }, member.name.slice(0, 1).toUpperCase()),
                    el('span', { class: 'lb-player-name' }, member.name, member.is_host ? ' 👑' : '',
                        member.mine ? el('span', { class: 'you' }, ' (you)') : null),
                    memberChip(member),
                    el('span', { class: 'spacer' }),
                    canKick ? el('button', { type: 'button', class: 'ghost small', title: `Remove ${member.name}`,
                        onclick: () => kick(member) }, 'Remove') : null),
                entries.length ? el('ul', { class: 'lb-entries' }, entries.map(entryRow)) : null);
        }));
        const mine = members.find((member) => member.mine);
        const ready = $('toggle-ready');
        ready.hidden = !mine || !['open', 'locked'].includes(snap.state) || !entriesByMember.has(mine.id);
        if (mine) {
            ready.textContent = mine.ready ? 'Not ready' : "I'm ready";
            ready.className = mine.ready ? '' : 'primary';
        }
    };

    const entryRow = (entry) => {
        const canEdit = entry.mine && editable();
        const canRemove = (entry.mine && editable()) || (isHost() && ['open', 'locked'].includes(snap.state));
        const problems = [...entry.blockers.map((text) => el('li', {}, text)),
            ...entry.warnings.filter((text) => !text.includes('test generation'))
                .map((text) => el('li', { class: 'warn' }, text))];
        return el('li', { class: 'lb-entry' },
            el('div', { class: 'lb-entry-main' },
                el('span', { class: 'lb-entry-name' }, entry.slot_name),
                el('span', { class: 'lb-entry-games' }, entry.games.join(' / ')),
                checkChip(entry),
                el('span', { class: 'lb-entry-tools' },
                    neededWorldButton(entry),
                    el('button', { type: 'button', class: 'ghost', title: canEdit ? 'Edit' : 'View',
                        onclick: () => openEntry(entry, canEdit) }, canEdit ? 'Edit' : 'View'),
                    canRemove ? el('button', { type: 'button', class: 'ghost', title: 'Remove',
                        onclick: () => removeEntry(entry) }, '✕') : null)),
            problems.length ? el('ul', { class: 'lb-entry-problems' }, problems) : null);
    };

    const canAddWorlds = () => {
        const policy = snap.settings.custom_worlds;
        return Boolean(me()) && editable() && (policy === 'open' || policy === 'approval' || (policy === 'host' && isHost()));
    };

    const neededWorldButton = (entry) => {
        const missing = entry.missing_games || [];
        if (!missing.length || !(entry.mine || isHost()) || !canAddWorlds()) return null;
        return el('button', { type: 'button', class: 'primary small',
            title: `Upload the APWorld for ${missing.join(' and ')}`,
            onclick: () => {
                const input = el('input', { type: 'file', accept: '.apworld' });
                input.addEventListener('change', () => {
                    if (input.files.length) uploadWorld(input.files[0], isHost());
                });
                input.click();
            } }, 'Upload Needed APWorld');
    };

    const kick = async (member) => {
        const ok = await dialog.confirm(`Remove ${member.name}?`,
            el('p', {}, 'Their YAMLs and APWorlds leave the lobby, and they can\'t join again.'), 'Remove');
        if (ok) call('POST', `/members/${member.id}/kick`);
    };

    const removeEntry = async (entry) => {
        const ok = await dialog.confirm(`Remove ${entry.slot_name}?`, el('p', {}, entry.games.join(' / ')), 'Remove');
        if (ok) call('DELETE', `/entries/${entry.id}`);
    };

    const renderAdd = () => {
        const member = me();
        const show = Boolean(member) && editable();
        $('add-yaml').hidden = !show;
        if (!show) return;
        const mine = (snap.entries || []).filter((entry) => entry.mine).length;
        const left = snap.settings.max_entries - mine;
        $('entries-left').textContent = left > 0 ? `${left} of ${snap.settings.max_entries} left` : 'No YAMLs left';
        ['build-yaml', 'write-yaml'].forEach((id) => { $(id).disabled = left <= 0; });
    };

    const worldPolicyNote = () => ({
        off: 'This lobby only uses the website\'s games.',
        host: 'Only the host adds APWorlds here.',
        approval: 'Add the APWorld for a game the website doesn\'t have, or a different version of one. The host approves each.',
        open: 'Add the APWorld for a game the website doesn\'t have, or a different version of one.',
    }[snap.settings.custom_worlds]);

    const renderWorlds = () => {
        const worlds = snap.worlds || [];
        const canAdd = canAddWorlds();
        $('worlds').hidden = !canAdd && !worlds.length;
        $('worlds-note').textContent = worldPolicyNote();
        $('world-upload-label').hidden = !canAdd;
        $('world-everyone').hidden = !(canAdd && isHost());
        put($('worlds-list'), ...worlds.map((world) => {
            const canRemove = (world.mine || isHost()) && ['open', 'locked'].includes(snap.state);
            return el('li', { class: 'lb-world' },
                el('strong', {}, world.game),
                world.version ? el('span', { class: 'muted small' }, `v${world.version}`) : null,
                world.for_everyone ? el('span', { class: 'chip info' }, 'For everyone') : el('span', { class: 'muted small' }, `by ${memberName(world.member_id)}`),
                world.on_website ? el('span', { class: 'chip plain', title: 'Replaces the website\'s version of this game' }, 'Replaces built-in') : null,
                world.status === 'pending' ? el('span', { class: 'chip warn' }, 'Waiting for approval') : null,
                el('span', { class: 'spacer' }),
                world.status === 'pending' && isHost() ? [
                    el('button', { type: 'button', class: 'primary', onclick: () => call('POST', `/worlds/${world.id}/review`, { approve: true }) }, 'Approve'),
                    el('button', { type: 'button', class: 'danger', onclick: () => call('POST', `/worlds/${world.id}/review`, { approve: false }) }, 'Reject'),
                ] : null,
                me() ? el('a', { class: 'lb-button ghost', href: `${base}/worlds/${world.id}`, download: world.filename, title: 'Download' }, '⭳') : null,
                canRemove ? el('button', { type: 'button', class: 'ghost', title: 'Remove',
                    onclick: () => call('DELETE', `/worlds/${world.id}`) }, '✕') : null);
        }));
    };

    const renderChat = () => {
        const log = $('chat-log');
        const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
        const myName = me()?.name?.toLowerCase();
        put(log, ...(snap.chat || []).map((message) => {
            if (message.system) {
                return el('div', { class: 'lb-msg system' }, message.body, el('span', { class: 'when' }, time(message.created_at)));
            }
            if (message.deleted) {
                return el('div', { class: 'lb-msg deleted' }, `${message.author}'s message was deleted.`);
            }
            const mentioned = myName && message.body.toLowerCase().includes(`@${myName}`);
            const mine = me() && message.member_id === me().member_id;
            return el('div', { class: 'lb-msg', style: mentioned ? { background: 'rgba(62,193,211,0.12)', borderRadius: '6px' } : null },
                el('span', { class: 'who', style: { color: colour(message.author) } }, message.author),
                message.body,
                el('span', { class: 'when' }, time(message.created_at)),
                (mine || isHost()) ? el('button', { type: 'button', class: 'ghost del', title: 'Delete',
                    onclick: () => call('DELETE', `/chat/${message.id}`) }, '✕') : null);
        }));
        if (nearBottom) log.scrollTop = log.scrollHeight;
        $('chat-form').hidden = !me();

        const newest = Math.max(0, ...(snap.chat || []).map((message) => message.id));
        if (newest > lastChatId && root.dataset.tab !== 'chat' && window.matchMedia('(max-width: 700px)').matches) {
            unreadChat += (snap.chat || []).filter((message) => message.id > lastChatId && !message.system).length;
        }
        lastChatId = newest;
        $('chat-badge').hidden = !unreadChat;
        $('chat-badge').textContent = unreadChat;
    };

    const renderSettings = () => {
        const settings = snap.settings;
        const server = settings.server;
        const generator = settings.generator;
        const facts = [
            ['Players', settings.max_players ? `up to ${settings.max_players}` : 'no limit'],
            ['YAMLs each', settings.max_entries],
            ['APWorlds', { off: 'website games only', host: 'host only', approval: 'with approval', open: 'anyone' }[settings.custom_worlds]],
            ['Release / collect', `${server.release_mode} / ${server.collect_mode}`],
            ['Remaining', server.remaining_mode],
            ['Hints', `${server.hint_cost}% · ${server.hint_mode}`],
            ['Spoiler', ['none', 'basic', 'playthrough', 'full'][generator.spoiler]],
            ['Plando', generator.plando.length ? generator.plando.join(', ') : 'off'],
            ...(snap.extra_slots || []).map((label) => ['Extra', label]),
            ['Closes after', `${settings.idle_hours} h idle`],
        ];
        if (generator.race) facts.unshift(['Mode', 'Race']);
        if (server.server_password) facts.push(['Server password', isHost() ? server.server_password : 'yes']);
        put($('settings-facts'), ...facts.flatMap(([term, value]) => [el('dt', {}, term), el('dd', {}, String(value))]));

        const host = isHost();
        const active = ['open', 'locked'].includes(snap.state);
        $('edit-settings').hidden = !(host && active);
        $('host-tools').hidden = !host;
        $('host-tools-note').hidden = !(host && active);
        $('lock-lobby').hidden = !active;
        $('lock-lobby').textContent = snap.state === 'locked' ? 'Unlock' : 'Lock';
        $('download-package').hidden = !active;
        $('download-package').href = `${base}/package.zip`;
        $('upload-result-label').hidden = !active;
        $('close-lobby').hidden = !(active || snap.state === 'done');
        $('reopen-lobby').hidden = !['done', 'closed'].includes(snap.state);
    };

    let editing = null;

    const openEntry = async (entry, canEdit) => {
        const response = await fetch(`${base}/entries/${entry.id}`);
        const text = response.ok ? await response.text() : '';
        editing = canEdit ? { entry } : null;
        $('yaml-dialog-title').textContent = entry.slot_name;
        $('yaml-text').value = text;
        $('yaml-text').readOnly = !canEdit;
        $('yaml-save').hidden = !canEdit;
        $('yaml-hint').textContent = canEdit ? 'Saving runs a new test generation of this YAML.' : entry.games.join(' / ');
        $('yaml-download').hidden = false;
        $('yaml-download').href = `${base}/entries/${entry.id}?download=1`;
        $('yaml-error').hidden = true;
        dialog.open($('yaml-dialog'));
    };

    const writeNew = () => {
        editing = { new: true };
        $('yaml-dialog-title').textContent = 'Write a YAML';
        $('yaml-text').readOnly = false;
        $('yaml-text').value = `name: ${(me()?.name || 'Player').replace(/[^\w]/g, '').slice(0, 16) || 'Player'}\ngame: \ndescription: Written in a Slotlock.GG lobby\n`;
        $('yaml-save').hidden = false;
        $('yaml-hint').textContent = 'Paste or write a player YAML. Tip: "Build one" fills in every option for you.';
        $('yaml-download').hidden = true;
        $('yaml-error').hidden = true;
        dialog.open($('yaml-dialog'));
    };

    $('yaml-form').addEventListener('submit', async (event) => {
        if (event.submitter?.value !== 'save' || !editing) return;
        event.preventDefault();
        const content = $('yaml-text').value;
        const result = editing.new
            ? await call('POST', '/entries', { content, filename: 'player.yaml' }, { quiet: true })
            : await call('PUT', `/entries/${editing.entry.id}`, { content }, { quiet: true });
        if (result.error) {
            $('yaml-error').textContent = result.error;
            $('yaml-error').hidden = false;
            return;
        }
        $('yaml-dialog').close();
        toast(editing.new ? 'YAML added.' : 'YAML saved.');
    });

    const uploadYamls = async (files) => {
        for (const file of files) {
            const data = new FormData();
            data.append('file', file);
            const result = await call('POST', '/entries', data);
            if (!result.error) toast(`${file.name} added.`);
        }
    };

    const uploadWorld = async (file, forEveryone) => {
        const data = new FormData();
        data.append('file', file);
        const everyone = forEveryone === undefined ? $('world-everyone-box').checked : forEveryone;
        data.append('for_everyone', everyone ? '1' : '0');
        toast(`Uploading ${file.name}…`);
        const result = await call('POST', '/worlds', data);
        if (!result.error) toast(`${file.name} added.`);
    };

    const handleFiles = (fileList) => {
        const files = [...fileList];
        const worlds = files.filter((file) => file.name.toLowerCase().endsWith('.apworld'));
        const yamls = files.filter((file) => !file.name.toLowerCase().endsWith('.apworld'));
        if (yamls.length) uploadYamls(yamls);
        worlds.forEach((file) => uploadWorld(file));
    };

    $('yaml-file').addEventListener('change', (event) => {
        handleFiles(event.target.files);
        event.target.value = '';
    });
    $('world-file').addEventListener('change', (event) => {
        if (event.target.files[0]) uploadWorld(event.target.files[0]);
        event.target.value = '';
    });
    const drop = $('drop-zone');
    ['dragenter', 'dragover'].forEach((type) => drop.addEventListener(type, (event) => {
        event.preventDefault();
        drop.classList.add('over');
    }));
    ['dragleave', 'drop'].forEach((type) => drop.addEventListener(type, () => drop.classList.remove('over')));
    drop.addEventListener('drop', (event) => {
        event.preventDefault();
        if (event.dataTransfer?.files?.length) handleFiles(event.dataTransfer.files);
    });

    $('write-yaml').addEventListener('click', writeNew);
    $('build-yaml').addEventListener('click', () => {
        $('build-game').value = '';
        dialog.open($('build-dialog'));
    });
    $('build-form').addEventListener('submit', (event) => {
        if (event.submitter?.value !== 'go') return;
        const game = $('build-game').value.trim();
        const known = [...$('build-games').options].some((option) => option.value === game);
        if (!known) {
            event.preventDefault();
            toast('Pick a game from the list.', true);
            return;
        }
        location.href = `/games/${encodeURIComponent(game)}/player-options?lobby=${encodeURIComponent(lobbyId)}`;
    });

    $('result-file').addEventListener('change', async (event) => {
        const file = event.target.files[0];
        event.target.value = '';
        if (!file) return;
        const data = new FormData();
        data.append('file', file);
        toast('Uploading the game…');
        await call('POST', '/result', data);
    });

    $('join-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const form = event.target;
        const result = await call('POST', '/join', { name: form.elements.name.value, password: form.elements.password.value }, { quiet: true });
        if (result.error) {
            toast(result.error, true);
            return;
        }
        localStorage.setItem('lobbyName', form.elements.name.value.trim());
        connect();
    });

    $('leave-lobby').addEventListener('click', async () => {
        const ok = await dialog.confirm('Leave the lobby?', el('p', {}, 'Your YAMLs and APWorlds leave with you.'), 'Leave');
        if (ok) call('POST', '/leave');
    });

    $('toggle-ready').addEventListener('click', () => {
        const mine = (snap.members || []).find((member) => member.mine);
        call('POST', '/ready', { ready: !mine?.ready });
    });

    $('chat-form').addEventListener('submit', async (event) => {
        event.preventDefault();
        const input = event.target.elements.body;
        const text = input.value.trim();
        if (!text) return;
        input.value = '';
        const result = await call('POST', '/chat', { body: text });
        if (result.error) input.value = text;
        $('chat-log').scrollTop = $('chat-log').scrollHeight;
    });

    $('share-link').addEventListener('click', async () => {
        const url = `${location.origin}/lobby/${lobbyId}`;
        try {
            await navigator.clipboard.writeText(url);
            toast('Lobby link copied.');
        } catch (error) {
            dialog.text('Lobby link', url);
        }
    });

    $('lock-lobby').addEventListener('click', () => call('POST', '/lock', { locked: snap.state !== 'locked' }));
    $('close-lobby').addEventListener('click', async () => {
        const ok = await dialog.confirm('Close the lobby?',
            el('p', {}, 'Nobody can add YAMLs anymore. You can reopen it while it exists; closed lobbies are deleted after a day.'), 'Close');
        if (ok) call('POST', '/close');
    });
    $('reopen-lobby').addEventListener('click', () => call('POST', '/reopen'));

    $('edit-settings').addEventListener('click', () => {
        const form = $('settings-form');
        form.elements.title.value = snap.title;
        form.elements.listed.value = snap.listed ? '1' : '0';
        form.elements.password.value = '';
        form.elements.clear_password.checked = false;
        LobbySettings.fill(form, snap.settings);
        $('settings-error').hidden = true;
        dialog.open($('settings-dialog'));
    });
    LobbySettings.watch($('settings-form'));
    $('settings-form').addEventListener('submit', async (event) => {
        if (event.submitter?.value !== 'save') return;
        event.preventDefault();
        const form = event.target;
        const changes = { ...LobbySettings.read(form), title: form.elements.title.value, listed: form.elements.listed.value === '1' };
        if (form.elements.clear_password.checked) changes.password = '';
        else if (form.elements.password.value) changes.password = form.elements.password.value;
        const result = await call('PATCH', '', changes, { quiet: true });
        if (result.error) {
            $('settings-error').textContent = result.error;
            $('settings-error').hidden = false;
            return;
        }
        $('settings-dialog').close();
        toast('Settings saved.');
    });

    const showLog = async (title, url) => {
        const response = await fetch(url);
        dialog.text(title, response.ok ? await response.text() : 'The log could not be loaded.');
    };

    $('lobby-tabs').addEventListener('click', (event) => {
        const button = event.target.closest('button[data-tab]');
        if (!button) return;
        root.dataset.tab = button.dataset.tab;
        $('lobby-tabs').querySelectorAll('button').forEach((tab) => tab.setAttribute('aria-selected', String(tab === button)));
        if (button.dataset.tab === 'chat') {
            unreadChat = 0;
            $('chat-badge').hidden = true;
            $('chat-log').scrollTop = $('chat-log').scrollHeight;
        }
        window.scrollTo({ top: 0 });
    });

    let socket = null;
    let pollTimer = null;
    let retry = 1000;

    const setConnection = (live) => {
        $('lobby-conn').className = `lb-conn${live ? ' live' : ''}`;
        $('lobby-conn').textContent = live ? 'Live' : 'Updating every few seconds';
    };

    const poll = () => {
        clearInterval(pollTimer);
        pollTimer = setInterval(async () => {
            if (document.hidden) return;
            try {
                const response = await fetch(`${base}/revision`);
                if (response.ok && (await response.json()).revision !== snap.revision) refresh();
            } catch (error) {

            }
        }, 5000);
    };

    const connect = () => {
        if (socket) {
            socket.onclose = null;
            socket.close();
            socket = null;
        }
        if (!snap.live || typeof WebSocket === 'undefined') {
            setConnection(false);
            poll();
            return;
        }
        const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
        socket = new WebSocket(`${scheme}://${location.host}/lobby-live/${lobbyId}`);
        socket.onopen = () => {
            retry = 1000;
            clearInterval(pollTimer);
            setConnection(true);
        };
        socket.onmessage = (event) => {
            const message = JSON.parse(event.data);
            if (message.type === 'revision' && message.revision !== snap.revision) refresh();
            if (message.type === 'online' && snap.members) {
                const online = new Set(message.members);
                snap.members.forEach((member) => { member.online = online.has(member.id); });
                renderPlayers();
            }
        };
        socket.onclose = () => {
            setConnection(false);
            poll();
            setTimeout(connect, retry);
            retry = Math.min(retry * 2, 30000);
        };
    };

    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) refresh();
    });

    render();
    connect();
})();
