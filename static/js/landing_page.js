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
        document.querySelectorAll('.features-grid, .about-project-grid, .cta-banner, .biodiversity-grid').forEach((grid) => {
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
