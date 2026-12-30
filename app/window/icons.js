'use strict';

// Single-stroke symbols share the foreground colour of their control.
const paths = {
    folder: 'M3 18V5a1 1 0 0 1 1-1h5l2 2h8a1 1 0 0 1 1 1v2M3 19l3-9h16l-3 9z',
    archive: 'M3 4h18v5H3zM5 9v11h14V9m-9 4h4',
    disk: 'M2 14l3-9h14l3 9v5H2zM2 14h20m-5 2.5h.2m-4 0h.2',
    plus: 'M12 4v16M4 12h16',
    join: 'M13 4h7v16h-7M3 12h12m-5-5 5 5-5 5',
    leave: 'M11 4H4v16h7m-2-8h12m-5-5 5 5-5 5',
    book: 'M12 6C9 4 5 4 2 5v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14',
    person: 'M16 8a4 4 0 1 0-8 0 4 4 0 0 0 8 0M5 20c0-7 14-7 14 0',
    team: 'M13 8a4 4 0 1 0-8 0 4 4 0 0 0 8 0M2 20c0-7 14-7 14 0m0-16a4 4 0 0 1 0 8m2 3q4 1 4 5',
    globe: 'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0M2 12h20M12 2q8 10 0 20-8-10 0-20',
    play: 'M22 12a10 10 0 1 0-20 0 10 10 0 0 0 20 0M10 8l6 4-6 4z',
    cube: 'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10',
    check: 'M4 12l5 5L20 6',
    warning: 'M12 3L2 20h20zM12 9v4m0 3v.3',
    search: 'M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 0 0 15 0M16 16l5 5',
    arrow: 'M5 12h14m-6-6 6 6-6 6',
    down: 'M6 9l6 6 6-6',
    export: 'M12 15V3M7 8l5-5 5 5M4 14v6h16v-6',
    download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    copy: 'M8 8h12v12H8zM16 8V4H4v12h4',
    sun: 'M16.5 12a4.5 4.5 0 1 0-9 0 4.5 4.5 0 0 0 9 0M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4',
    moon: 'M20.5 14A8.5 8.5 0 0 1 10 3.5 8.5 8.5 0 1 0 20.5 14',
    sliders: 'M3 7h10m6 0h2M3 17h2m6 0h10M19 7a3 3 0 1 0-6 0 3 3 0 0 0 6 0M11 17a3 3 0 1 0-6 0 3 3 0 0 0 6 0'
};

function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('viewBox', '0 0 24 24');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    path.setAttribute('d', paths[name]);
    svg.append(path);
    return svg;
}
