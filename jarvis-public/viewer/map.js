// Map UI integration with Three.js Globe and Leaflet
const MAP_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const MAP_TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>';

class MapUI {
    constructor() {
        this.container = document.createElement('div');
        this.container.className = 'map-container';
        this.container.id = 'map-container';
        this.container.style.cssText = 'position:fixed;top:0;left:0;width:100vw;height:100vh;z-index:9999;background:#04070e;display:none;';

        // Three.js Canvas container
        this.canvas = document.createElement('div');
        this.canvas.id = 'map-view';
        this.canvas.style.cssText = 'width:100%;height:100%;position:absolute;top:0;left:0;z-index:1;';
        this.container.appendChild(this.canvas);

        // Leaflet Map container (initially hidden/transparent)
        this.leafletContainer = document.createElement('div');
        this.leafletContainer.id = 'leaflet-map-view';
        this.leafletContainer.style.cssText = 'width:100%;height:100%;position:absolute;top:0;left:0;z-index:2;opacity:0;transition:opacity 0.6s ease;pointer-events:none;';
        this.container.appendChild(this.leafletContainer);

        // Search Bar for City Navigation
        const searchBox = document.createElement('div');
        searchBox.className = 'map-search-box';
        searchBox.style.cssText = 'position:absolute;top:20px;left:20px;z-index:10000;display:flex;gap:8px;';

        this.searchInput = document.createElement('input');
        this.searchInput.type = 'text';
        this.searchInput.placeholder = 'Search city or location (e.g. Athens)...';
        this.searchInput.style.cssText = 'background:rgba(11,20,34,0.85);color:#e8f1f8;border:1px solid rgba(150,205,235,0.25);padding:10px 16px;border-radius:999px;width:280px;outline:none;font-family:sans-serif;font-size:13px;';
        this.searchInput.onkeydown = (e) => {
            if (e.key === 'Enter') this.searchLocation(this.searchInput.value);
        };
        searchBox.appendChild(this.searchInput);

        const searchBtn = document.createElement('button');
        searchBtn.innerText = 'Search';
        searchBtn.style.cssText = 'background:rgba(111,227,245,0.15);color:#6fe3f5;border:1px solid rgba(111,227,245,0.3);padding:10px 18px;cursor:url(/cursors/hand.svg) 12 3, pointer;border-radius:999px;font-family:sans-serif;font-weight:500;font-size:13px;';
        searchBtn.onclick = () => this.searchLocation(this.searchInput.value);
        searchBox.appendChild(searchBtn);

        this.container.appendChild(searchBox);

        // UI Overlay (Close button)
        const overlay = document.createElement('div');
        overlay.className = 'map-ui-overlay';
        overlay.style.cssText = 'position:absolute;top:20px;right:20px;z-index:10000;';

        const closeBtn = document.createElement('button');
        closeBtn.className = 'map-close-btn';
        closeBtn.innerText = '[CLOSE MAP]';
        closeBtn.style.cssText = 'background:rgba(11,20,34,0.74);color:#e8f1f8;border:1px solid rgba(150,205,235,0.14);padding:10px 20px;cursor:url(/cursors/hand.svg) 12 3, pointer;border-radius:999px;font-family:sans-serif;';
        closeBtn.onclick = () => this.close();
        overlay.appendChild(closeBtn);
        this.container.appendChild(overlay);

        document.body.appendChild(this.container);
        this.active = false;
        this.initialized = false;
        this.leafletInitialized = false;
    }

    open() {
        if (this.active) return;
        this.active = true;
        this.container.style.display = 'block';
        document.body.classList.add('map-active');

        if (!this.initialized) {
            this.initialized = true;
            this.initResources();
        } else if (this.camera && this.renderer) {
            this.animateZoomIn();
        }
    }

    close() {
        if (!this.active) return;
        this.active = false;
        this.container.style.display = 'none';
        document.body.classList.remove('map-active');
        if (this.leafletContainer) {
            this.leafletContainer.style.opacity = '0';
            this.leafletContainer.style.pointerEvents = 'none';
        }
        window.dispatchEvent(new CustomEvent('jarvis-cmd', { detail: 'close map' }));
    }

    initResources() {
        // Load Leaflet CSS and JS
        const leafletCss = document.createElement('link');
        leafletCss.rel = 'stylesheet';
        leafletCss.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
        document.head.appendChild(leafletCss);

        const leafletJs = document.createElement('script');
        leafletJs.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
        leafletJs.onload = () => {
            // Load Three.js
            const script1 = document.createElement('script');
            script1.src = 'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js';
            script1.onload = () => {
                const script2 = document.createElement('script');
                script2.src = 'https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js';
                script2.onload = () => this.buildGlobeScene();
                document.head.appendChild(script2);
            };
            document.head.appendChild(script1);
        };
        document.head.appendChild(leafletJs);
    }

    initLeafletMap(lat = 37.9838, lon = 23.7275, zoom = 13) {
        if (this.leafletInitialized || !window.L) return;
        this.leafletInitialized = true;

        this.leafletMap = L.map('leaflet-map-view', {
            zoomControl: false,
            attributionControl: false
        }).setView([lat, lon], zoom);

        L.tileLayer(MAP_TILE_URL, {
            maxZoom: 19,
            subdomains: 'abcd',
            attribution: MAP_TILE_ATTRIBUTION
        }).addTo(this.leafletMap);
    }

    buildGlobeScene() {
        const THREE = window.THREE;
        if (!THREE) return;

        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color('#04070e');

        this.camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.1, 1000);
        this.camera.position.set(0, 0, 400);

        this.renderer = new THREE.WebGLRenderer({ antialias: true });
        this.renderer.setSize(this.container.clientWidth, this.container.clientHeight);
        this.canvas.appendChild(this.renderer.domElement);

        // Lighting for Earth texture
        const ambientLight = new THREE.AmbientLight(0xffffff, 1.0);
        this.scene.add(ambientLight);

        const directionalLight = new THREE.DirectionalLight(0xffffff, 1.5);
        directionalLight.position.set(5, 3, 5);
        this.scene.add(directionalLight);

        // Globe sphere with Earth Texture
        const geometry = new THREE.SphereGeometry(20, 64, 64);
        const textureLoader = new THREE.TextureLoader();

        textureLoader.load(
            'textures/earth_atmos_2048.jpg',
            (texture) => {
                const material = new THREE.MeshStandardMaterial({
                    map: texture,
                    roughness: 0.8,
                    metalness: 0.1
                });
                this.globeMesh = new THREE.Mesh(geometry, material);
                this.scene.add(this.globeMesh);
            },
            undefined,
            (err) => {
                console.warn('Failed to load earth texture, falling back to colored sphere', err);
                const material = new THREE.MeshBasicMaterial({ color: 0x3a9dc5 });
                this.globeMesh = new THREE.Mesh(geometry, material);
                this.scene.add(this.globeMesh);
            }
        );

        // Atmosphere glow
        const glowGeo = new THREE.SphereGeometry(21.5, 64, 64);
        const glowMat = new THREE.MeshBasicMaterial({ color: 0x6fe3f5, transparent: true, opacity: 0.15, side: THREE.BackSide });
        this.scene.add(new THREE.Mesh(glowGeo, glowMat));

        // Controls
        this.controls = new THREE.OrbitControls(this.camera, this.renderer.domElement);
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.05;
        this.controls.minDistance = 25;
        this.controls.maxDistance = 350;

        // Render loop & Crossfade check
        const animate = () => {
            if (!this.active) return;
            requestAnimationFrame(animate);

            if (this.globeMesh && this.camera.position.z > 60) {
                this.globeMesh.rotation.y += 0.002;
            }

            if (this.controls) {
                this.controls.update();
            }

            // Check camera z-position for Leaflet crossfade midpoint (around z = 60)
            const z = this.camera.position.z;
            if (z <= 70) {
                if (!this.leafletInitialized) {
                    this.initLeafletMap();
                }
                const opacity = Math.min(1, Math.max(0, (70 - z) / 20));
                this.leafletContainer.style.opacity = opacity;
                this.leafletContainer.style.pointerEvents = opacity > 0.5 ? 'auto' : 'none';
                if (this.canvas) this.canvas.style.opacity = Math.max(0, 1 - opacity * 1.5);
            } else {
                if (this.leafletContainer) {
                    this.leafletContainer.style.opacity = '0';
                    this.leafletContainer.style.pointerEvents = 'none';
                }
                if (this.canvas) this.canvas.style.opacity = '1';
            }

            if (this.renderer && this.scene && this.camera) {
                this.renderer.render(this.scene, this.camera);
            }
        };
        animate();

        this.animateZoomIn();

        window.addEventListener('resize', () => {
            if (!this.camera || !this.renderer) return;
            this.camera.aspect = this.container.clientWidth / this.container.clientHeight;
            this.camera.updateProjectionMatrix();
            this.renderer.setSize(this.container.clientWidth, this.container.clientHeight);
        });
    }

    animateZoomIn() {
        if (!this.camera) return;
        const startZ = 400;
        const targetZ = 45; // Close enough to trigger Leaflet crossfade
        const duration = 2000;
        const startTime = performance.now();

        const step = (now) => {
            const elapsed = now - startTime;
            const progress = Math.min(elapsed / duration, 1);
            const ease = 1 - Math.pow(1 - progress, 3);
            this.camera.position.z = startZ + (targetZ - startZ) * ease;
            if (progress < 1 && this.active) {
                requestAnimationFrame(step);
            }
        };
        requestAnimationFrame(step);
    }

    async searchLocation(query) {
        if (!query.trim()) return;
        try {
            const res = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(query)}`);
            const data = await res.json();
            if (data && data.length > 0) {
                const lat = parseFloat(data[0].lat);
                const lon = parseFloat(data[0].lon);

                if (this.camera) {
                    this.camera.position.set(0, 0, 50);
                }
                if (!this.leafletInitialized) {
                    this.initLeafletMap(lat, lon, 13);
                } else {
                    this.leafletMap.setView([lat, lon], 13);
                }
                this.leafletContainer.style.opacity = '1';
                this.leafletContainer.style.pointerEvents = 'auto';
                if (this.canvas) this.canvas.style.opacity = '0';
            } else {
                alert('Location not found, sir.');
            }
        } catch (e) {
            console.error('Search failed', e);
            alert('Location search failed, sir.');
        }
    }
}

const mapUIInstance = new MapUI();
window.mapUI = mapUIInstance;

window.addEventListener('jarvis-cmd', (e) => {
    if (e.detail === 'open map') window.mapUI.open();
    else if (e.detail === 'close map') window.mapUI.close();
});
