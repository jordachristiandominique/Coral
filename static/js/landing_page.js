document.addEventListener('DOMContentLoaded', function () {
    // The header sits over the hero, then follows as a solid bar once the hero has passed.
    // Without this script it simply scrolls away with the hero.
    const header = document.querySelector('[data-landing-header]');
    const hero = document.querySelector('.landing-hero');
    if (header && hero && 'IntersectionObserver' in window) {
        new IntersectionObserver(([entry]) => {
            header.classList.toggle('is-stuck', !entry.isIntersecting);
        }, { rootMargin: '-80px 0px 0px 0px' }).observe(hero);
    }

    // Click or arrow-key tabs. Returns the function that selects a given tab.
    const setUpTabs = (section) => {
        const tabs = Array.from(section.querySelectorAll('[role="tab"]'));
        const selectTab = (tab) => {
            tabs.forEach((other) => {
                const selected = other === tab;
                other.setAttribute('aria-selected', String(selected));
                other.tabIndex = selected ? 0 : -1;
                document.getElementById(other.getAttribute('aria-controls')).hidden = !selected;
            });
        };

        tabs.forEach((tab, index) => {
            tab.addEventListener('click', () => selectTab(tab));
            tab.addEventListener('keydown', (event) => {
                const target = {
                    ArrowLeft: (index - 1 + tabs.length) % tabs.length,
                    ArrowRight: (index + 1) % tabs.length,
                    Home: 0,
                    End: tabs.length - 1
                }[event.key];
                if (target === undefined) {
                    return;
                }
                event.preventDefault();
                selectTab(tabs[target]);
                tabs[target].focus();
            });
        });

        return selectTab;
    };

    // Reef photos: before and after review.
    const reefPhotos = document.getElementById('reef-photos');
    if (reefPhotos) {
        setUpTabs(reefPhotos);
    }

    // Demo video: YouTube loads only once the visitor asks to play it.
    const demoVideo = document.querySelector('[data-demo-video]');
    if (demoVideo) {
        demoVideo.addEventListener('click', (event) => {
            // Modified clicks follow the link to YouTube.
            if (event.ctrlKey || event.metaKey || event.shiftKey) {
                return;
            }
            event.preventDefault();
            const player = document.createElement('iframe');
            player.src = `https://www.youtube-nocookie.com/embed/${demoVideo.dataset.demoVideo}?autoplay=1&rel=0`;
            player.title = 'CoralSense demo video';
            player.allow = 'autoplay; encrypted-media; fullscreen; picture-in-picture';
            player.allowFullscreen = true;
            // YouTube refuses to play (Error 153) under Django's default same-origin referrer policy.
            player.referrerPolicy = 'strict-origin-when-cross-origin';
            demoVideo.replaceWith(player);
            player.focus();
        });
    }

    // Application screenshots: one tab per role, one large image per tab.
    const previews = document.getElementById('previews');
    if (previews) {
        const selectTab = setUpTabs(previews);

        // "See ..." links on the feature cards open the matching screenshot; the link itself scrolls here.
        document.querySelectorAll('[data-preview-link]').forEach((link) => {
            link.addEventListener('click', () => {
                const thumb = document.getElementById(link.dataset.previewLink);
                const panel = thumb && thumb.closest('.preview-panel');
                if (panel) {
                    selectTab(document.getElementById(panel.getAttribute('aria-labelledby')));
                    thumb.click();
                }
            });
        });

        const dialog = previews.querySelector('.preview-dialog');
        const dialogImage = dialog.querySelector('img');

        previews.querySelectorAll('.preview-panel').forEach((panel) => {
            const open = panel.querySelector('[data-preview-open]');
            const image = open.querySelector('img');
            const title = panel.querySelector('[data-preview-title]');
            const caption = panel.querySelector('[data-preview-caption]');
            const thumbs = panel.querySelectorAll('.preview-thumb');

            thumbs.forEach((thumb) => {
                thumb.addEventListener('click', () => {
                    const name = thumb.querySelector('span').textContent;
                    thumbs.forEach((other) => other.setAttribute('aria-pressed', String(other === thumb)));
                    image.src = thumb.dataset.full;
                    image.alt = thumb.dataset.alt;
                    open.href = thumb.dataset.full;
                    open.setAttribute('aria-label', `Enlarge screenshot: ${name}`);
                    title.textContent = name;
                    caption.textContent = thumb.dataset.caption;
                });
            });

            open.addEventListener('click', (event) => {
                // Modified clicks and old browsers follow the link to the image itself.
                if (event.ctrlKey || event.metaKey || event.shiftKey || typeof dialog.showModal !== 'function') {
                    return;
                }
                event.preventDefault();
                dialogImage.src = image.src;
                dialogImage.alt = image.alt;
                dialog.querySelector('#preview-dialog-title').textContent = title.textContent;
                dialog.showModal();
            });
        });

        dialog.querySelector('.preview-dialog-close').addEventListener('click', () => dialog.close());
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) {
                dialog.close();
            }
        });
    }

    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (!prefersReducedMotion && 'IntersectionObserver' in window) {
        // Apply the hidden starting state instantly; otherwise already-rendered
        // elements animate *out* first and can skip their entrance.
        const root = document.documentElement;
        root.classList.add('reveal-setup');

        const revealOnce = (entries, observe) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) {
                    return;
                }

                entry.target.classList.add('is-visible');
                observe.unobserve(entry.target);
            });
        };

        const revealObserver = new IntersectionObserver(revealOnce, {
            threshold: 0.2,
            rootMargin: '0px 0px -8% 0px'
        });

        const addReveal = (element, direction, delay = 0) => {
            if (!element) {
                return;
            }

            element.classList.add('landing-slide', `landing-slide-${direction}`);
            element.style.setProperty('--reveal-delay', `${delay}s`);

            // Drop the reveal classes once the entrance is done so hover transitions work as before.
            const cleanUp = (event) => {
                if (event.target !== element || event.propertyName !== 'transform'
                    || !element.classList.contains('is-visible')) {
                    return;
                }

                element.classList.remove('landing-slide', `landing-slide-${direction}`, 'is-visible');
                element.style.removeProperty('--reveal-delay');
                element.removeEventListener('transitionend', cleanUp);
            };
            element.addEventListener('transitionend', cleanUp);

            revealObserver.observe(element);
        };

        // Our Approach: text from the left, map from the right.
        addReveal(document.querySelector('.landing-intro > div:first-child'), 'left');
        addReveal(document.querySelector('.landing-intro-card'), 'right', 0.1);

        // Section headings rise into place.
        document.querySelectorAll(
            '.features-header, .workflow-header, .about-project-header, .biodiversity-header, .public-dashboard-callout'
        ).forEach((header) => addReveal(header, 'up'));

        // Card rows: left half from the left, right half from the right, a middle card rises.
        document.querySelectorAll('.about-project-grid, .cta-banner, .biodiversity-grid').forEach((grid) => {
            const cards = Array.from(grid.children);
            const middle = (cards.length - 1) / 2;

            cards.forEach((card, index) => {
                let direction = 'up';
                if (index < middle) {
                    direction = 'left';
                } else if (index > middle) {
                    direction = 'right';
                }
                addReveal(card, direction, index * 0.1);
            });
        });

        // Feature cards sit in two rows of three, so each row rises left to right.
        document.querySelectorAll('.features-grid > *').forEach((card, index) => {
            addReveal(card, 'up', (index % 3) * 0.1);
        });

        // Timeline steps reveal one by one: left cards slide in from the left, right cards from the right.
        const workflowTimeline = document.querySelector('.workflow-timeline');
        if (workflowTimeline) {
            workflowTimeline.classList.add('workflow-animate');

            // The line may be taller than the viewport, so it starts drawing as soon as it enters.
            new IntersectionObserver(revealOnce, { threshold: 0 }).observe(workflowTimeline);

            const workflowObserver = new IntersectionObserver(revealOnce, {
                threshold: 0.35,
                rootMargin: '0px 0px -8% 0px'
            });

            workflowTimeline.querySelectorAll('.workflow-item').forEach((item) => workflowObserver.observe(item));
        }

        void root.offsetHeight; // commit the hidden state before re-enabling transitions
        root.classList.remove('reveal-setup');
    }

    const mapElement = document.getElementById('davao-gulf-map');
    if (!mapElement || typeof L === 'undefined') {
        return;
    }

    const davaoGulfCenter = [6.84, 125.72];
    const map = L.map('davao-gulf-map', {
        zoomControl: true,
        scrollWheelZoom: false
    }).setView(davaoGulfCenter, 9);

    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 19,
        attribution: 'Tiles &copy; <a href="https://www.esri.com/">Esri</a>'
    }).addTo(map);

    L.marker(davaoGulfCenter)
        .addTo(map)
        .bindPopup('<strong>Davao Gulf</strong><br>Survey area.')
        .openPopup();
});
