(function () {
    const panel = document.querySelector('[data-notification-feed]');
    if (!panel) return;

    const feed = panel.dataset.notificationFeed;
    const list = panel.querySelector('[data-notif-list]');
    const dropdown = panel.querySelector('[data-notif-dropdown]');
    const badge = panel.querySelector('[data-notif-badge]');
    const markAll = panel.querySelector('[data-notif-markread]');
    const approval = panel.querySelector('[data-approval-result]');
    const period = 10000;
    let timer;
    let stopped = false;
    let inFlight = false;
    let updating = false;
    let changeVersion = 0;
    let delay = period;
    let previousItems = '';
    const seen = new Set(Array.from(panel.querySelectorAll('[data-notif-id]'), row => Number(row.dataset.notifId)));

    function schedule(wait) {
        clearTimeout(timer);
        if (!stopped && !document.hidden && !updating) timer = setTimeout(refresh, wait);
    }

    function render(items, unreadCount) {
        badge.textContent = unreadCount;
        badge.hidden = unreadCount === 0;
        markAll.hidden = unreadCount === 0;
        const signature = JSON.stringify(items);
        if (signature === previousItems) return;
        previousItems = signature;

        const focused = document.activeElement;
        const focusedId = focused.closest('[data-notif-id]')?.dataset.notifId;
        const focusedSelector = focused.matches('[data-notif-status]') ? '[data-notif-status]' : 'a';
        const rows = items.map(item => {
            const row = document.createElement('div');
            row.className = item.is_read ? 'notif-item' : 'notif-item is-unread';
            row.dataset.notifId = item.id;
            const url = new URL(item.url || '/', location.origin);
            const localLink = item.url && url.origin === location.origin;
            const title = document.createElement(localLink ? 'a' : 'span');
            title.className = 'notif-item-msg';
            title.textContent = item.message;
            if (localLink) title.href = url.href;
            const time = document.createElement('time');
            const date = new Date(item.created_at);
            time.className = 'notif-item-time';
            time.dateTime = item.created_at;
            time.textContent = date.toLocaleString(undefined, {
                dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Manila',
            });
            const action = document.createElement('button');
            action.type = 'button';
            action.className = 'notif-markread notif-item-action';
            action.dataset.notifStatus = String(!item.is_read);
            action.textContent = item.is_read ? 'Mark as unread' : 'Mark as read';
            row.append(title, time, action);
            return row;
        });
        if (!rows.length) {
            const empty = document.createElement('p');
            empty.className = 'notif-empty';
            empty.textContent = 'You have no notifications yet.';
            rows.push(empty);
        }
        list.replaceChildren(...rows);
        if (focusedId) {
            const replacement = rows.find(row => row.dataset.notifId === focusedId)?.querySelector(focusedSelector);
            (replacement || panel.querySelector('[data-notif-trigger]')).focus();
        }
    }

    async function refresh() {
        if (stopped || inFlight || updating || document.hidden) return;
        inFlight = true;
        const version = changeVersion;
        try {
            const response = await fetch(feed, {
                headers: {'Accept': 'application/json'}, cache: 'no-store',
                signal: AbortSignal.timeout(8000),
            });
            if (response.redirected || response.status === 401 || response.status === 403) {
                stopped = true;
                return;
            }
            if (!response.ok) throw new Error('Unable to refresh notifications.');
            const data = await response.json();
            if (updating || version !== changeVersion) return;
            delay = period;
            if (approval && data.researcher_approved) {
                approval.hidden = false;
                document.querySelector('[data-approval-heading]').textContent = 'Account Approved';
                document.querySelector('[data-pending-review]').hidden = true;
                document.querySelector('[data-pending-intro]').hidden = true;
                stopped = true;
            }
            if (list) {
                const arrivals = data.items.filter(item => !item.is_read && !seen.has(item.id));
                data.items.forEach(item => seen.add(item.id));
                render(data.items, data.unread_count);
                if (arrivals.length && typeof Toast !== 'undefined') {
                    const message = arrivals.length === 1 ? arrivals[0].message : `You have ${arrivals.length} new notifications.`;
                    Toast.show(message, 'info');
                }
            }
        } catch {
            delay = Math.min(delay * 2, 60000);
        } finally {
            inFlight = false;
            schedule(version === changeVersion ? delay : 0);
        }
    }

    if (dropdown) {
        dropdown.addEventListener('click', async event => {
            const action = event.target.closest('[data-notif-status], [data-notif-markread]');
            if (!action || updating) return;
            const row = action.closest('[data-notif-id]');
            const url = row ? dropdown.dataset.statusUrl : dropdown.dataset.markreadUrl;
            const body = row ? new URLSearchParams({id: row.dataset.notifId, is_read: action.dataset.notifStatus}) : undefined;
            updating = true;
            changeVersion++;
            action.disabled = true;
            clearTimeout(timer);
            try {
                const response = await fetch(url, {
                    method: 'POST', body,
                    headers: {'X-CSRFToken': dropdown.dataset.csrf, 'Accept': 'application/json'},
                    signal: AbortSignal.timeout(8000),
                });
                if (!response.ok || response.redirected) throw new Error('Unable to update notification.');
            } catch {
                if (typeof Toast !== 'undefined') Toast.show('Could not update notifications. Please try again.', 'danger');
            } finally {
                updating = false;
                action.disabled = false;
                if (!inFlight) refresh();
            }
        });
    }

    document.addEventListener('visibilitychange', () => schedule(0));
    window.addEventListener('online', () => schedule(0));
    schedule(0);
}());
