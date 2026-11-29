/**
 * AeroPulse • Urban Air Quality Intelligence Platform
 * Main Frontend Controller (ES6+ Vanilla JavaScript)
 */

'use strict';

const VIEW_META = [
  { id: 'overview', label: 'Command Centre', desc: 'Current AQI, basin spatial map, weather & alerts', prompt: 'What is today’s air quality & primary pollutant?' },
  { id: 'monitoring', label: 'Live Air Intelligence', desc: '6 criteria pollutants with WHO 2021 benchmarks', prompt: 'Inspect PM2.5, PM10, NO₂, SO₂, CO & O₃ readings' },
  { id: 'map-view', label: 'Geo Intelligence', desc: 'Interactive station map, hotspots & wind vectors', prompt: 'Locate neighborhood pollution hotspots on the map' },
  { id: 'stations', label: 'Monitoring Stations', desc: 'Searchable sensor nodes & historical charts', prompt: 'Check station availability & sensor status' },
  { id: 'analytics', label: 'Predictive Analytics', desc: 'Historical observations & 24h forecast band', prompt: 'Review historical trends & 24h forecast outlook' },
  { id: 'assistant', label: 'AI Air Copilot', desc: 'Grounded environmental Q&A & city comparisons', prompt: 'Ask AI Copilot about precautions or compare cities' },
  { id: 'comparison', label: 'City Comparison', desc: 'Normalized side-by-side comparison across cities', prompt: 'Compare Pune, Mumbai & Delhi under one standard' },
  { id: 'health', label: 'Family Wellness', desc: 'Non-diagnostic precautions for sensitive groups', prompt: 'Explore outdoor activity awareness for families' },
  { id: 'indoor', label: 'Indoor Air Advisor', desc: 'Ventilation guidance linked to outdoor AQI', prompt: 'Check when to ventilate or filter indoor air' },
  { id: 'settings', label: 'Settings', desc: 'AQI standards, alerts, Copilot preferences & exports', prompt: 'Customize AQI standards, alerts, and exports' }
];

const DEFAULT_SETTINGS = {
  tempUnit: 'celsius',
  aqiStandard: 'epa',
  alertThreshold: 100,
  defaultCity: 'new-york',
  dataSourceMode: (typeof window !== 'undefined' && window.location?.protocol?.startsWith('http')) ? 'flask-live' : 'demo',
  toastAlerts: true,
  sensitiveAlerts: true,
  showSuggestions: true,
  saveChatSession: false
};

const AeroApp = {
  currentCityId: 'new-york',
  activeCityData: null,
  activeSection: 'overview',
  activeRange: '24h',
  activeHealthTab: 'general',
  selectedPollutantId: 'pm25',
  mapFilter: 'all',
  theme: 'dark',
  leafletMap: null,
  commandMiniMap: null,
  miniTileLayer: null,
  mainTileLayer: null,
  miniMarkersGroup: null,
  stationMarkersGroup: null,
  coverageGroup: null,
  charts: {
    historicalAqi: null,
    forecastAqi: null,
    pmTrend: null,
    diurnalCycle: null,
    subIndexBreakdown: null,
    comparisonRadar: null,
    stationHistory: null
  },
  settings: { ...DEFAULT_SETTINGS },
  chatSessionId: `ap-sess-${Math.random().toString(36).slice(2, 10)}`,
  chatMessages: [],
  chatIsBusy: false,
  _chatCooldownUntil: 0,

  async init() {
    this.loadSavedSettings();
    const hasHttpOrigin = typeof window !== 'undefined' && window.location?.protocol?.startsWith('http');
    const capsPromise = (hasHttpOrigin && window.AeroDataService)
      ? window.AeroDataService.getCapabilities().catch(() => null)
      : Promise.resolve(null);
    this.currentCityId = this.settings.defaultCity || 'new-york';
    this.initTheme();
    this.updateGreeting();
    this.populateComparisonSelects();
    this.bindNavigation();
    this.bindQuickCommandPalette();
    this.bindCitySelection();
    this.bindSearchAutocomplete();
    this.bindModalsAndNotifications();
    this.bindStationDirectoryControls();
    this.bindAssistantChat();
    this.bindAnalyticsControls();
    this.bindHealthTabs();
    this.bindComparisonSelectors();
    this.bindSettingsControls();
    this.bindExportTools();

    const citySel = document.getElementById('quickCitySelect');
    if (citySel && window.AERO_DEMO_CITIES?.[this.currentCityId]) {
      citySel.value = this.currentCityId;
    }

    this.initCommandMiniMap();
    this.initLeafletMap();
    const [prefetchedCaps] = await Promise.all([
      capsPromise,
      this.loadCityData(this.currentCityId)
    ]);
    if (hasHttpOrigin && window.AeroDataService && !this._hasSavedModePreference) {
      let fallbackMode = null;
      if (!prefetchedCaps) fallbackMode = 'demo';
      else if (prefetchedCaps.capabilities?.live_open_meteo_enabled === false) fallbackMode = 'flask-demo';
      if (fallbackMode && this.settings.dataSourceMode !== fallbackMode) {
        this.settings.dataSourceMode = fallbackMode;
        window.AeroDataService.setMode(fallbackMode);
        await this.loadCityData(this.currentCityId);
      }
    }
    this.renderStationsDirectory();
    this.restoreOrRenderWelcomeChat();
    this.refreshCopilotStatus(prefetchedCaps);

    if (window.lucide) window.lucide.createIcons();
  },

  loadSavedSettings() {
    this._hasSavedModePreference = false;
    try {
      const raw = localStorage.getItem('aeropulse_settings');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') {
          if (typeof parsed.dataSourceMode === 'string') {
            this._hasSavedModePreference = true;
          }
          this.settings = { ...DEFAULT_SETTINGS, ...parsed };
        }
      }
    } catch (_) { /* ignore storage errors */ }
    const validModes = ['demo', 'flask-demo', 'flask-live'];
    const resolvedMode = validModes.includes(this.settings.dataSourceMode)
      ? this.settings.dataSourceMode
      : DEFAULT_SETTINGS.dataSourceMode;
    this.settings.dataSourceMode = resolvedMode;
    window.AeroDataService?.setMode(resolvedMode);
  },

  persistSettings() {
    try {
      localStorage.setItem('aeropulse_settings', JSON.stringify(this.settings));
    } catch (_) { /* ignore storage errors */ }
  },

  initTheme() {
    let saved = 'dark';
    try {
      const stored = localStorage.getItem('aeropulse_theme');
      if (stored === 'light' || stored === 'dark') saved = stored;
    } catch (_) { /* ignore storage errors */ }
    this.applyTheme(saved, false);

    document.getElementById('themeToggleBtn')?.addEventListener('click', () => {
      this.applyTheme(this.theme === 'dark' ? 'light' : 'dark', true);
    });
  },

  applyTheme(nextTheme, refreshVisuals = true) {
    this.theme = nextTheme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = this.theme;
    try { localStorage.setItem('aeropulse_theme', this.theme); } catch (_) { /* ignore */ }

    const icon = document.getElementById('themeToggleIcon');
    if (icon) {
      icon.setAttribute('data-lucide', this.theme === 'dark' ? 'sun' : 'moon');
    }
    document.querySelectorAll('input[name="settingsTheme"]').forEach(r => {
      r.checked = r.value === this.theme;
    });

    if (refreshVisuals) {
      this.syncMapTileTheme();
      if (this.activeSection === 'analytics') this.renderAnalyticsCharts(this.activeRange);
      if (this.activeSection === 'comparison') this.renderCityComparison();
      if (window.lucide) window.lucide.createIcons();
    }
  },

  _tileSpec(useFallback = false) {
    if (useFallback) {
      return this.theme === 'light'
        ? {
            url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}',
            options: {
              attribution: '&copy; OpenStreetMap contributors &copy; Esri',
              maxZoom: 16,
              className: 'ap-esri-tiles'
            }
          }
        : {
            url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
            options: {
              attribution: '&copy; OpenStreetMap contributors &copy; Esri',
              maxZoom: 16,
              className: 'ap-esri-tiles'
            }
          };
    }
    return {
      url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      options: {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19,
        className: 'ap-osm-tiles'
      }
    };
  },

  _attachTileLayer(mapInstance, mapKey, withAttribution = true) {
    if (!mapInstance || typeof L === 'undefined') return null;
    const isMini = mapKey === 'mini';
    const existingLayer = isMini ? this.miniTileLayer : this.mainTileLayer;
    if (existingLayer) {
      mapInstance.removeLayer(existingLayer);
    }

    const useFallback = Boolean(this._mapTileFallback && this._mapTileFallback[mapKey]);
    const spec = this._tileSpec(useFallback);
    const opts = { ...spec.options };
    if (!withAttribution) delete opts.attribution;

    const layer = L.tileLayer(spec.url, opts);
    let errCount = 0;

    layer.on('tileload', () => {
      errCount = 0;
      this._setMapTileWarning(mapKey, null);
    });

    layer.on('tileerror', (err) => {
      errCount += 1;
      console.warn(`[AeroPulse Map] Tile load failed (${mapKey}, attempt ${errCount}):`, err?.tile?.src || spec.url);
      if (errCount >= 4) {
        if (!useFallback) {
          this._mapTileFallback = { ...(this._mapTileFallback || {}), [mapKey]: true };
          console.warn(`[AeroPulse Map] Switching ${mapKey} map to Esri fallback basemap.`);
          this._attachTileLayer(mapInstance, mapKey, withAttribution);
        } else {
          this._setMapTileWarning(mapKey, 'Map tiles unavailable (offline/blocked) — station markers remain active.');
        }
      }
    });

    layer.addTo(mapInstance);
    if (isMini) this.miniTileLayer = layer;
    else this.mainTileLayer = layer;
    return layer;
  },

  _setMapTileWarning(mapKey, message) {
    const hostId = mapKey === 'mini' ? 'commandMiniMap' : 'leafletMap';
    const host = document.getElementById(hostId)?.parentElement;
    if (!host) return;
    const pillId = `tileWarn-${mapKey}`;
    let pill = document.getElementById(pillId);
    if (!message) {
      if (pill) pill.remove();
      return;
    }
    if (!pill) {
      pill = document.createElement('div');
      pill.id = pillId;
      pill.className = 'map-tile-status';
      host.appendChild(pill);
    }
    pill.textContent = message;
  },

  syncMapTileTheme() {
    if (typeof L === 'undefined') return;
    if (this.commandMiniMap) {
      this._attachTileLayer(this.commandMiniMap, 'mini', false);
    }
    if (this.leafletMap) {
      this._attachTileLayer(this.leafletMap, 'main', true);
    }
  },

  updateGreeting() {
    const el = document.getElementById('greetingLine');
    if (!el) return;
    const hr = new Date().getHours();
    const greet = hr < 12 ? 'Good Morning' : (hr < 17 ? 'Good Afternoon' : 'Good Evening');
    el.textContent = `${greet} • Understand Your Air. Protect Your Tomorrow.`;
  },

  populateComparisonSelects() {
    const cities = Object.values(window.AERO_DEMO_CITIES);
    const s1 = document.getElementById('compareCity1');
    const s2 = document.getElementById('compareCity2');
    const s3 = document.getElementById('compareCity3');
    if (!s1 || !s2 || !s3) return;

    const opts = cities.map(c => `<option value="${c.id}">${c.name}, ${c.country}</option>`).join('');
    s1.innerHTML = opts;
    s2.innerHTML = opts;
    s3.innerHTML = `<option value="none">-- None --</option>` + opts;

    s1.value = 'pune';
    s2.value = 'mumbai';
    s3.value = 'delhi';
  },

  bindQuickCommandPalette() {
    const openBtn = document.getElementById('openQuickCommandBtn');
    const backdrop = document.getElementById('quickCommandModalBackdrop');
    const closeBtn = document.getElementById('closeQuickCmdBtn');
    const input = document.getElementById('quickCommandInput');

    const open = () => {
      if (!backdrop) return;
      backdrop.classList.remove('hidden');
      if (input) {
        input.value = '';
        this.renderQuickJumpList('');
        setTimeout(() => input.focus(), 30);
      }
    };
    const close = () => backdrop?.classList.add('hidden');

    openBtn?.addEventListener('click', open);
    closeBtn?.addEventListener('click', close);
    backdrop?.addEventListener('click', (e) => { if (e.target === backdrop) close(); });
    input?.addEventListener('input', (e) => this.renderQuickJumpList(e.target.value));

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        open();
      } else if (e.key === 'Escape' && backdrop && !backdrop.classList.contains('hidden')) {
        close();
      }
    });
  },

  renderQuickJumpList(query) {
    const container = document.getElementById('quickJumpList');
    const backdrop = document.getElementById('quickCommandModalBackdrop');
    if (!container) return;

    const q = (query || '').trim().toLowerCase();
    const viewMatches = VIEW_META.filter(v => !q || v.label.toLowerCase().includes(q) || v.desc.toLowerCase().includes(q));
    const cityMatches = Object.values(window.AERO_DEMO_CITIES).filter(c =>
      !q ||
      c.name.toLowerCase().includes(q) ||
      c.country.toLowerCase().includes(q) ||
      (c.state && c.state.toLowerCase().includes(q))
    );

    const viewHtml = viewMatches.map(v => `
      <button type="button" class="quick-jump-btn" data-jump-view="${v.id}">
        <i data-lucide="compass"></i>
        <div style="flex:1;"><strong>${v.label}</strong><small>${v.desc}</small></div>
        <span class="badge-subtle">Module</span>
      </button>
    `).join('');

    const cityHtml = cityMatches.slice(0, 6).map(c => {
      const sim = window.AeroDataService.buildLocalCityTelemetry(c.id, this.settings.aqiStandard);
      return `
        <button type="button" class="quick-jump-btn" data-jump-city="${c.id}">
          <i data-lucide="map-pin"></i>
          <div style="flex:1;"><strong>${c.name}, ${c.country}</strong><small>Switch active urban basin</small></div>
          <span class="aqi-badge ${sim.statusClass}">AQI ${sim.aqi}</span>
        </button>
      `;
    }).join('');

    container.innerHTML = (viewHtml + cityHtml) || `<p class="text-muted">No matching modules or cities.</p>`;

    container.querySelectorAll('[data-jump-view]').forEach(btn => {
      btn.addEventListener('click', () => {
        const vid = btn.getAttribute('data-jump-view');
        backdrop?.classList.add('hidden');
        this.navigateToSection(vid);
      });
    });

    container.querySelectorAll('[data-jump-city]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const cid = btn.getAttribute('data-jump-city');
        backdrop?.classList.add('hidden');
        await this.loadCityData(cid);
        this.showToast(`Switched active city to ${window.AERO_DEMO_CITIES[cid].name}.`, 'info');
      });
    });

    if (window.lucide) window.lucide.createIcons();
  },

  bindNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    const mobileMenuBtn = document.getElementById('mobileMenuBtn');

    navItems.forEach(item => {
      item.addEventListener('click', () => {
        const target = item.getAttribute('data-target');
        this.navigateToSection(target);
        if (window.innerWidth <= 940) {
          sidebar.classList.remove('open');
          backdrop.classList.remove('active');
        }
      });
    });

    if (mobileMenuBtn) {
      mobileMenuBtn.addEventListener('click', () => {
        sidebar.classList.toggle('open');
        backdrop.classList.toggle('active');
      });
    }
    if (backdrop) {
      backdrop.addEventListener('click', () => {
        sidebar.classList.remove('open');
        backdrop.classList.remove('active');
      });
    }

    document.querySelectorAll('.link-btn[data-target]').forEach(btn => {
      btn.addEventListener('click', () => this.navigateToSection(btn.getAttribute('data-target')));
    });

    document.getElementById('expandMapBtn')?.addEventListener('click', () => this.navigateToSection('map-view'));
    document.getElementById('askCopilotInsightBtn')?.addEventListener('click', () => this.navigateToSection('assistant'));
    document.getElementById('stationDeepAnalysisBtn')?.addEventListener('click', () => this.navigateToSection('analytics'));
  },

  navigateToSection(sectionId) {
    document.querySelectorAll('.nav-item').forEach(btn => {
      btn.classList.toggle('active', btn.getAttribute('data-target') === sectionId);
    });
    document.querySelectorAll('.view-section').forEach(sec => {
      sec.classList.toggle('active', sec.id === `section-${sectionId}`);
    });
    this.activeSection = sectionId;

    const meta = VIEW_META.find(v => v.id === sectionId);
    const pillPrompt = document.getElementById('askPillPrompt');
    if (pillPrompt && meta) pillPrompt.textContent = meta.prompt;

    if (sectionId === 'overview' && this.commandMiniMap) {
      setTimeout(() => {
        this.commandMiniMap.invalidateSize();
        if (this.activeCityData) this.commandMiniMap.setView(this.activeCityData.coords, 11);
      }, 80);
    }
    if (sectionId === 'map-view' && this.leafletMap) {
      setTimeout(() => {
        this.leafletMap.invalidateSize();
        if (this.activeCityData) this.leafletMap.setView(this.activeCityData.coords, 11);
      }, 80);
    }
    if (sectionId === 'stations') this.renderStationsDirectory();
    if (sectionId === 'analytics') setTimeout(() => this.renderAnalyticsCharts(this.activeRange), 50);
    if (sectionId === 'comparison') setTimeout(() => this.renderCityComparison(), 50);
    if (sectionId === 'indoor') this.renderIndoorContext();

    if (window.lucide) window.lucide.createIcons();
  },

  bindCitySelection() {
    const quickSelect = document.getElementById('quickCitySelect');
    if (quickSelect) {
      quickSelect.addEventListener('change', async (e) => {
        await this.loadCityData(e.target.value);
      });
    }

    const refreshBtn = document.getElementById('refreshDataBtn');
    const refreshIcon = document.getElementById('refreshIcon');
    if (refreshBtn) {
      refreshBtn.addEventListener('click', async () => {
        if (refreshIcon) refreshIcon.classList.add('spin-animation');
        await this.loadCityData(this.currentCityId, { bypassCache: true });
        if (refreshIcon) refreshIcon.classList.remove('spin-animation');
        this.showToast(`Telemetry refreshed for ${this.activeCityData?.name || this.currentCityId}.`, 'success');
      });
    }
  },

  bindSearchAutocomplete() {
    const searchInput = document.getElementById('citySearchInput');
    const clearBtn = document.getElementById('searchClearBtn');
    const dropdown = document.getElementById('searchDropdown');
    if (!searchInput || !dropdown) return;

    searchInput.addEventListener('input', (e) => {
      const q = e.target.value.trim().toLowerCase();
      if (q.length > 0) {
        clearBtn.classList.remove('hidden');
        this.renderSearchResults(q, dropdown);
      } else {
        clearBtn.classList.add('hidden');
        dropdown.classList.add('hidden');
      }
    });

    clearBtn.addEventListener('click', () => {
      searchInput.value = '';
      clearBtn.classList.add('hidden');
      dropdown.classList.add('hidden');
      searchInput.focus();
    });

    document.addEventListener('click', (e) => {
      if (!searchInput.contains(e.target) && !dropdown.contains(e.target)) {
        dropdown.classList.add('hidden');
      }
    });
  },

  renderSearchResults(query, container) {
    const matches = Object.values(window.AERO_DEMO_CITIES).filter(c =>
      c.name.toLowerCase().includes(query) ||
      c.country.toLowerCase().includes(query) ||
      (c.state && c.state.toLowerCase().includes(query)) ||
      (c.stations || []).some(s => s.name.toLowerCase().includes(query))
    );

    if (matches.length === 0) {
      container.innerHTML = `<div style="padding:12px; font-size:12px; color:var(--ap-muted); text-align:center;">No cities or stations match "${this.escapeHtml(query)}".</div>`;
      container.classList.remove('hidden');
      return;
    }

    container.innerHTML = matches.map(c => {
      const sim = window.AeroDataService.buildLocalCityTelemetry(c.id, this.settings.aqiStandard);
      return `
        <div class="search-dropdown-item" data-city-id="${c.id}">
          <div>
            <div class="item-city-name">${c.name}</div>
            <div class="item-city-sub">${c.state ? c.state + ', ' : ''}${c.country}</div>
          </div>
          <span class="aqi-badge ${sim.statusClass}">AQI ${sim.aqi}</span>
        </div>
      `;
    }).join('');
    container.classList.remove('hidden');

    container.querySelectorAll('.search-dropdown-item').forEach(el => {
      el.addEventListener('click', async () => {
        const cid = el.getAttribute('data-city-id');
        const inp = document.getElementById('citySearchInput');
        const clr = document.getElementById('searchClearBtn');
        if (inp) inp.value = '';
        if (clr) clr.classList.add('hidden');
        container.classList.add('hidden');
        await this.loadCityData(cid);
        this.showToast(`Switched active city to ${window.AERO_DEMO_CITIES[cid].name}.`, 'info');
      });
    });
  },

  bindModalsAndNotifications() {
    const notifBtn = document.getElementById('notificationBtn');
    const notifPopover = document.getElementById('notificationPopover');
    const markAllReadBtn = document.getElementById('markAllReadBtn');

    if (notifBtn && notifPopover) {
      notifBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        notifPopover.classList.toggle('hidden');
      });
      document.addEventListener('click', (e) => {
        if (!notifPopover.contains(e.target) && !notifBtn.contains(e.target)) {
          notifPopover.classList.add('hidden');
        }
      });
      if (markAllReadBtn) {
        markAllReadBtn.addEventListener('click', () => {
          document.querySelectorAll('.notification-item.unread').forEach(i => i.classList.remove('unread'));
          const dot = document.getElementById('notificationDot');
          if (dot) dot.style.display = 'none';
        });
      }
    }

    const demoBadge = document.getElementById('demoBadgeWrap');
    const backendBtn = document.getElementById('openBackendModalBtn');
    const infoModal = document.getElementById('infoModalBackdrop');
    const openInfo = () => infoModal.classList.remove('hidden');
    const closeInfo = () => infoModal.classList.add('hidden');
    if (demoBadge) demoBadge.addEventListener('click', openInfo);
    if (backendBtn) backendBtn.addEventListener('click', openInfo);
    document.getElementById('closeInfoModalBtn')?.addEventListener('click', closeInfo);
    document.getElementById('ackInfoModalBtn')?.addEventListener('click', closeInfo);

    const stModal = document.getElementById('stationModalBackdrop');
    const closeStModal = () => stModal.classList.add('hidden');
    document.getElementById('closeStationModalBtn')?.addEventListener('click', closeStModal);
    document.getElementById('doneStationModalBtn')?.addEventListener('click', closeStModal);

    document.getElementById('dismissBannerBtn')?.addEventListener('click', () => {
      document.getElementById('globalDisclaimerBanner')?.classList.add('dismissed');
    });
  },

  async loadCityData(cityId, options = {}) {
    this._cityRequestSeq = (this._cityRequestSeq || 0) + 1;
    const reqSeq = this._cityRequestSeq;
    if (this._cityAbortController) {
      try { this._cityAbortController.abort(); } catch (_) {}
    }
    this._cityAbortController = new AbortController();

    this.currentCityId = cityId;
    const quickSelect = document.getElementById('quickCitySelect');
    if (quickSelect && quickSelect.value !== cityId) quickSelect.value = cityId;

    const data = await window.AeroDataService.getCityData(cityId, this.settings.aqiStandard, {
      signal: this._cityAbortController.signal,
      bypassCache: Boolean(options.bypassCache)
    });
    if (reqSeq !== this._cityRequestSeq || data?._aborted) return;
    this.activeCityData = data;

    this.updateModeIndicators(data);
    this.renderCommandCentre(data);
    this.renderDetailedPollutantsGrid(data);
    this.updateCommandMiniMap(data);
    this.updateMapForCity(data);
    this.renderHealthProfile(this.activeHealthTab);
    this.renderIndoorContext();

    if (this.activeSection === 'stations') this.renderStationsDirectory();
    if (this.activeSection === 'analytics') await this.renderAnalyticsCharts(this.activeRange);
    if (this.activeSection === 'comparison') await this.renderCityComparison();

    const aiCtx = document.getElementById('aiContextCity');
    if (aiCtx) {
      const aqiTxt = data.aqi !== null ? data.aqi : 'Unavailable';
      aiCtx.textContent = `Context: ${data.name} (${data.standard.toUpperCase()} AQI: ${aqiTxt})`;
    }
    if (this.settings.toastAlerts && data.aqi !== null && data.aqi > this.settings.alertThreshold && this._lastAlertToastCity !== `${cityId}:${data.aqi}`) {
      this._lastAlertToastCity = `${cityId}:${data.aqi}`;
      this.showToast(`${data.name} AQI (${data.aqi}) exceeds your > ${this.settings.alertThreshold} alert threshold.`, 'warning');
    }

    if (window.lucide) window.lucide.createIcons();
  },

  updateModeIndicators(data) {
    const mode = data.data_mode || 'demo';
    const pillText = mode === 'live' ? 'LIVE DATA' : (mode === 'unavailable' ? 'UNAVAILABLE' : 'DEMO DATA');
    const pillClass = `data-mode-pill ${mode}`;

    ['overviewDataModePill', 'monitoringDataModePill', 'stationsDataModePill', 'healthDataModePill'].forEach(id => {
      const el = document.getElementById(id);
      if (el) { el.className = pillClass; el.textContent = pillText; }
    });

    const topTag = document.getElementById('topbarModeTag');
    const topSub = document.getElementById('topbarModeSub');
    const topWrap = document.getElementById('demoBadgeWrap');
    const sbDot = document.getElementById('sidebarStatusDot');
    const sbTitle = document.getElementById('sidebarEngineTitle');
    const sbLabel = document.getElementById('backendStatusLabel');
    const stdMeta = window.AeroAqiEngine.standardMeta(this.settings.aqiStandard);

    if (topTag && topSub && topWrap) {
      topTag.textContent = pillText;
      topWrap.className = `demo-badge-wrap mode-${mode}`;
      topSub.textContent = mode === 'live' ? 'Open-Meteo' : (mode === 'unavailable' ? 'Offline' : 'Simulated');
    }
    if (sbDot) sbDot.className = `status-indicator-dot ${mode}`;
    if (sbTitle) sbTitle.textContent = mode === 'live' ? 'Mode: Live Provider' : (mode === 'unavailable' ? 'Mode: Unavailable' : 'Mode: Demo Simulation');
    if (sbLabel) sbLabel.textContent = stdMeta.label;
    const tbStd = document.getElementById('topbarStandardLabel');
    if (tbStd) tbStd.textContent = stdMeta.label;

    const banner = document.getElementById('globalDisclaimerBanner');
    const bannerTxt = document.getElementById('globalBannerText');
    if (banner && bannerTxt) {
      if (mode === 'live') {
        banner.classList.add('live-banner');
        bannerTxt.innerHTML = `<strong>LIVE TELEMETRY ACTIVE:</strong> Displaying live atmospheric observations from Open-Meteo (CAMS/ECMWF) for <strong>${this.escapeHtml(data.name)}</strong>.`;
      } else if (mode === 'unavailable') {
        banner.classList.remove('live-banner');
        bannerTxt.innerHTML = `<strong>LIVE DATA UNAVAILABLE:</strong> External telemetry could not be reached right now; unavailable readings remain clearly marked.`;
      } else {
        banner.classList.remove('live-banner');
        bannerTxt.innerHTML = `<strong>DEMO MODE NOTICE:</strong> Displaying curated urban air-quality baseline data with transparent source and standard normalization.`;
      }
    }
  },

  _aqiStrokeColor(aqi, standard) {
    if (aqi === null || aqi === undefined) return '#94a3b8';
    if (standard === 'eu') {
      if (aqi <= 25) return '#b8f1dd';
      if (aqi <= 50) return '#7dd3fc';
      if (aqi <= 75) return '#fde68a';
      return '#ffc8b8';
    }
    if (aqi <= 50) return '#b8f1dd';
    if (aqi <= 100) return '#fde68a';
    if (aqi <= 150) return '#fdba74';
    return '#ffc8b8';
  },

  _pinColor(aqi) {
    if (aqi === null || aqi === undefined) return '#64748b';
    if (aqi <= 50) return '#16a34a';
    if (aqi <= 100) return '#d97706';
    if (aqi <= 150) return '#ea580c';
    if (aqi <= 200) return '#dc2626';
    if (aqi <= 300) return '#9333ea';
    return '#9f1239';
  },

  renderCommandCentre(data) {
    const stdMeta = window.AeroAqiEngine.standardMeta(data.standard);
    document.getElementById('overviewCityName').textContent = `${data.name} Metropolitan Area`;
    document.getElementById('overviewSubline').textContent = `${data.state ? data.state + ', ' : ''}${data.country} • Standard: ${stdMeta.label}`;
    document.getElementById('overviewLastUpdated').textContent = data.lastUpdatedLabel || 'Unavailable';
    document.getElementById('aqiStandardSubtitle').textContent = data.aqiLimitations || `Calculated via ${stdMeta.label} • Index ≠ Raw Concentration`;
    document.getElementById('overviewSourceAttr').textContent = data.data_source || 'Demo Simulation';
    document.getElementById('overviewFreshness').textContent = data.freshness || 'Snapshot';

    const aqiValEl = document.getElementById('overviewAqiValue');
    const aqiUnitEl = document.getElementById('overviewAqiUnit');
    const aqiBadge = document.getElementById('aqiBadgeStatus');
    const circle = document.getElementById('aqiCircleProgress');
    const pointer = document.getElementById('aqiSpectrumPointer');

    aqiValEl.textContent = data.aqi !== null && data.aqi !== undefined ? data.aqi : 'N/A';
    aqiValEl.style.color = (data.aqi !== null && data.aqi !== undefined)
      ? (data.statusColor || 'var(--ap-ink)')
      : 'var(--ap-muted)';
    aqiUnitEl.textContent = stdMeta.unit;
    aqiBadge.className = `aqi-badge ${data.statusClass}`;
    aqiBadge.textContent = data.status;

    document.getElementById('aqiStatusHeadline').textContent = data.headline || data.status;
    document.getElementById('aqiStatusDetail').textContent = data.healthInterpretation || data.description || '';
    document.getElementById('overviewPrimaryPollutant').textContent = data.primaryPollutant || 'Unavailable';
    document.getElementById('overviewWhoComparison').textContent = data.whoComparison || 'Unavailable';

    if (circle) {
      const arcLength = 251.2;
      circle.setAttribute('stroke-dasharray', String(arcLength));
      if (data.aqi === null || data.aqi === undefined) {
        circle.setAttribute('stroke-dashoffset', String(arcLength));
        circle.setAttribute('stroke', '#94a3b8');
      } else {
        const ratio = Math.min(1, Math.max(0, data.aqi / stdMeta.maxScale));
        const offset = Math.round((arcLength * (1 - ratio)) * 10) / 10;
        circle.setAttribute('stroke-dashoffset', String(offset));
        circle.setAttribute('stroke', 'url(#aqiGaugeSpectrum)');
      }
    }

    if (pointer) {
      if (data.aqi === null || data.aqi === undefined) {
        pointer.style.left = '0%';
      } else {
        const pct = Math.min(98, Math.max(2, Math.round((data.aqi / 350) * 100)));
        pointer.style.left = `${pct}%`;
      }
    }

    const w = data.weather || {};
    const isF = this.settings.tempUnit === 'fahrenheit';
    const tempVal = isF ? w.tempF : w.tempC;
    document.getElementById('weatherTemp').textContent = tempVal !== null && tempVal !== undefined ? `${tempVal} ${isF ? '°F' : '°C'}` : 'Unavailable';
    document.getElementById('weatherHumidity').textContent = w.humidity !== null && w.humidity !== undefined ? `${w.humidity}%` : 'Unavailable';
    document.getElementById('weatherWind').textContent = w.windSpeed && w.windSpeed !== 'Unavailable' ? `${w.windSpeed} ${w.windDirection || ''}` : 'Unavailable';
    document.getElementById('weatherPressure').textContent = w.pressure || 'Unavailable';
    document.getElementById('weatherUv').textContent = w.uvIndex || 'Unavailable';
    document.getElementById('weatherVisibility').textContent = w.visibility || 'Unavailable';
    document.getElementById('weatherConditionSub').textContent = w.condition || 'Local weather context';

    const insightsEl = document.getElementById('environmentalInsightsList');
    if (insightsEl) {
      const onlineStations = (data.stations || []).filter(s => s.aqi !== null);
      const hotspot = onlineStations.length ? onlineStations.reduce((a, b) => (a.aqi >= b.aqi ? a : b)) : null;
      const pm25 = data.pollutants?.pm25;
      const changeStr = (pm25 && pm25.trendDelta !== null && pm25.trendDelta !== undefined)
        ? `PM2.5 ${pm25.trendDelta > 0 ? 'rose +' : 'changed '}${pm25.trendDelta} µg/m³ vs prior reading`
        : 'Recent delta unavailable for live snapshot';

      insightsEl.innerHTML = `
        <div class="insight-tile">
          <span class="insight-tile-label">Current Interpretation</span>
          <span class="insight-tile-val">${data.aqi !== null ? `${data.status} (${data.aqi} ${stdMeta.unit})` : 'Readings Unavailable'}</span>
        </div>
        <div class="insight-tile">
          <span class="insight-tile-label">Main Contributing Pollutant</span>
          <span class="insight-tile-val">${data.primaryPollutant || 'Unavailable'}</span>
        </div>
        <div class="insight-tile">
          <span class="insight-tile-label">Recent Change</span>
          <span class="insight-tile-val">${changeStr}</span>
        </div>
        <div class="insight-tile">
          <span class="insight-tile-label">Local Hotspot / Next Action</span>
          <span class="insight-tile-val">${hotspot ? `${hotspot.name} (AQI ${hotspot.aqi}). ` : ''}${data.recommendations?.outdoor?.status || 'Monitor updates.'}</span>
        </div>
      `;
    }

    this.renderAlerts(data);
    this.renderQuickPollutantsGrid(data);

    const recs = data.recommendations || {};
    this.updateRecCard('recOutdoor', recs.outdoor, 'recOutdoorStatus', 'recOutdoorDesc');
    this.updateRecCard('recVentilation', recs.ventilation, 'recVentStatus', 'recVentDesc');
    this.updateRecCard('recSensitive', recs.sensitive, 'recSensStatus', 'recSensDesc');
    this.updateRecCard('recMask', recs.mask, 'recMaskStatus', 'recMaskDesc');
  },

  renderAlerts(data) {
    let alerts = [...(data.alerts || [])];
    if (!this.settings.sensitiveAlerts) {
      alerts = alerts.filter(a => a.id !== 'alert-aqi-sensitive');
    }
    if (data.aqi !== null && data.aqi > this.settings.alertThreshold && !alerts.some(a => a.id === 'user-thresh')) {
      alerts.unshift({
        id: 'user-thresh',
        severity: 'warning',
        kind: 'measured',
        title: `Custom Threshold Exceeded (> ${this.settings.alertThreshold})`,
        message: `${data.name} AQI (${data.aqi}) exceeds your configured alert threshold of ${this.settings.alertThreshold}.`
      });
    }
    const threshBadge = document.getElementById('alertThresholdBadge');
    if (threshBadge) threshBadge.textContent = `AQI > ${this.settings.alertThreshold}`;

    const feed = document.getElementById('commandAlertsFeed');
    const popList = document.getElementById('notificationList');
    const html = alerts.map(a => `
      <div class="alert-row severity-${a.severity}">
        <div class="notif-icon ${a.severity === 'critical' ? 'critical' : (a.severity === 'warning' ? 'warning' : 'info')}">
          <i data-lucide="${a.severity === 'critical' ? 'alert-octagon' : (a.severity === 'warning' ? 'alert-triangle' : 'info')}"></i>
        </div>
        <div>
          <div class="alert-row-title">
            <span>${this.escapeHtml(a.title)}</span>
            <span class="badge-subtle">${a.kind === 'measured' ? 'Measured' : (a.kind === 'forecast' ? 'Forecast' : 'System')}</span>
          </div>
          <p class="alert-row-msg">${this.escapeHtml(a.message)}</p>
        </div>
      </div>
    `).join('');

    if (feed) feed.innerHTML = html || `<div class="form-caption">No active alerts for ${data.name}.</div>`;
    if (popList) {
      popList.innerHTML = alerts.map(a => `
        <div class="notification-item unread">
          <div class="notif-icon ${a.severity === 'critical' ? 'critical' : (a.severity === 'warning' ? 'warning' : 'info')}"><i data-lucide="bell"></i></div>
          <div>
            <p class="notif-title">${this.escapeHtml(a.title)}</p>
            <p class="notif-body">${this.escapeHtml(a.message)}</p>
            <span class="notif-time">${data.lastUpdatedLabel || 'Latest'}</span>
          </div>
        </div>
      `).join('');
    }
  },

  updateRecCard(cardId, rec, statusId, descId) {
    const card = document.getElementById(cardId);
    if (!card || !rec) return;
    const iconDiv = card.querySelector('.rec-icon');
    if (iconDiv) iconDiv.className = `rec-icon ${rec.class}`;
    document.getElementById(statusId).textContent = rec.status;
    document.getElementById(descId).textContent = rec.desc;
  },

  renderQuickPollutantsGrid(data) {
    const container = document.getElementById('quickPollutantsGrid');
    if (!container) return;
    const order = ['pm25', 'pm10', 'no2', 'so2', 'co', 'o3'];
    if (!order.includes(this.selectedPollutantId)) this.selectedPollutantId = 'pm25';

    container.innerHTML = order.map(k => {
      const p = data.pollutants[k];
      if (!p) return '';
      const hasVal = p.value !== null && p.value !== undefined;
      const barW = hasVal && p.percent !== null ? Math.min(p.percent, 100) : 0;
      const accent = !hasVal ? '#64748b' : (p.value > p.limit * 2 ? '#ef4444' : (p.value > p.limit ? '#ea580c' : (p.value > p.limit * 0.7 ? '#d97706' : '#16a34a')));
      const trendTxt = p.trendDelta !== null && p.trendDelta !== undefined
        ? `${p.trendDelta > 0 ? '↑ +' : (p.trendDelta < 0 ? '↓ ' : '→ ')}${p.trendDelta} ${p.unit}`
        : 'Trend unavailable';
      const trendClr = p.trendDirection === 'up' ? 'var(--ap-coral)' : (p.trendDirection === 'down' ? 'var(--ap-teal)' : 'var(--ap-muted)');
      const subIdx = data.subIndices ? data.subIndices[k] : undefined;
      const isSelected = this.selectedPollutantId === k;

      return `
        <div class="quick-pollutant-card ${isSelected ? 'is-selected' : ''}" role="button" tabindex="0" data-pollutant-key="${k}" aria-pressed="${isSelected}">
          <div class="qp-accent-bar" style="background:${accent};"></div>
          <div>
            <div class="qp-header">
              <span class="qp-symbol">${p.symbol}</span>
              <div class="qp-badges">
                ${subIdx !== undefined ? `<span class="qp-subindex-chip">Idx ${subIdx}</span>` : ''}
                <span class="qp-status-chip" style="color:${accent};">${p.status}</span>
              </div>
            </div>
            <div class="qp-val-row">
              <span class="qp-val">${hasVal ? p.value : 'N/A'}</span>
              <span class="qp-unit">${hasVal ? p.unit : 'Unavailable'}</span>
            </div>
            <div class="qp-trend" style="color:${trendClr};">${trendTxt}</div>
          </div>
          <div>
            <div class="qp-bar-wrap"><div class="qp-bar-fill" style="width:${barW}%; background-color:${accent};"></div></div>
            <span class="qp-target">${hasVal ? `${p.percent}% of ref (${p.limit})` : 'No reading available'}</span>
          </div>
        </div>
      `;
    }).join('');

    const selectPollutant = (key) => {
      this.selectedPollutantId = key;
      container.querySelectorAll('.quick-pollutant-card').forEach(card => {
        const active = card.getAttribute('data-pollutant-key') === key;
        card.classList.toggle('is-selected', active);
        card.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
      this.renderSelectedPollutantInspector(data);
    };

    container.querySelectorAll('.quick-pollutant-card').forEach(card => {
      const key = card.getAttribute('data-pollutant-key');
      card.addEventListener('click', () => selectPollutant(key));
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectPollutant(key);
        }
      });
    });

    this.renderSelectedPollutantInspector(data);
  },

  renderSelectedPollutantInspector(data) {
    const el = document.getElementById('selectedPollutantInspector');
    if (!el || !data?.pollutants) return;
    const key = this.selectedPollutantId || 'pm25';
    const p = data.pollutants[key];
    if (!p) {
      el.classList.add('hidden');
      return;
    }
    el.classList.remove('hidden');
    const hasVal = p.value !== null && p.value !== undefined;
    const subIdx = data.subIndices ? data.subIndices[key] : undefined;
    const stdLabel = (data.standard || this.settings.aqiStandard || 'epa').toUpperCase();
    el.innerHTML = `
      <div class="spi-main">
        <span class="qp-subindex-chip">${this.escapeHtml(p.symbol)} • ${this.escapeHtml(p.name)}</span>
        <span class="text-muted">${this.escapeHtml(p.impact || 'Ambient pollutant telemetry')}</span>
      </div>
      <div class="spi-metrics">
        <span>Concentration: <strong>${hasVal ? `${p.value} ${this.escapeHtml(p.unit)}` : 'Unavailable'}</strong></span>
        <span>Threshold Ratio: <strong>${hasVal && p.percent !== null ? `${p.percent}% of ${p.limit} ${this.escapeHtml(p.unit)}` : 'Unavailable'}</strong></span>
        <span>${stdLabel} Sub-Index: <strong>${subIdx !== undefined ? subIdx : 'N/A'}</strong></span>
      </div>
    `;
  },

  renderDetailedPollutantsGrid(data) {
    const container = document.getElementById('pollutantsDetailGrid');
    const tsBadge = document.getElementById('monitoringTimestampBadge');
    if (tsBadge) tsBadge.textContent = `Timestamp: ${data.lastUpdatedLabel || 'Unavailable'}`;
    if (!container) return;

    const order = ['pm25', 'pm10', 'no2', 'so2', 'co', 'o3'];
    container.innerHTML = order.map(k => {
      const p = data.pollutants[k];
      if (!p) return '';
      const hasVal = p.value !== null && p.value !== undefined;
      const subIdx = data.subIndices ? data.subIndices[k] : undefined;
      const progressW = hasVal ? Math.min((p.value / (p.limit * 1.5)) * 100, 100) : 0;
      const barColor = !hasVal ? '#64748b' : (p.value > p.limit ? '#ef4444' : (p.value > p.limit * 0.7 ? '#d97706' : '#16a34a'));
      const badgeClass = !hasVal ? 'status-unavailable' : (p.value > p.limit ? 'status-unhealthy' : (p.value > p.limit * 0.7 ? 'status-moderate' : 'status-good'));
      return `
        <div class="pollutant-detail-card">
          <div>
            <div class="pcard-top">
              <div><span class="pcard-symbol">${p.symbol}</span><span class="pcard-name">${p.name}</span></div>
              <span class="aqi-badge ${badgeClass}">${p.status}</span>
            </div>
            <div class="pcard-reading-row">
              <span class="pcard-value">${hasVal ? p.value : 'Unavailable'}</span>
              <span class="pcard-unit">${hasVal ? p.unit : ''}</span>
            </div>
            <div class="form-caption" style="margin-bottom:8px;">
              ${subIdx !== undefined ? `Sub-Index (${data.standard.toUpperCase()}): <strong class="mono-num" style="color:var(--ap-teal);">${subIdx}</strong>` : 'Sub-index not computed'}
            </div>
            <div class="pcard-progress-bar"><div class="pcard-progress-fill" style="width:${progressW}%; background-color:${barColor};"></div></div>
            <div class="pcard-benchmarks-row">
              <span>0</span><span>Ref: ${p.limit} ${p.unit}</span><span>${Math.round(p.limit * 1.5)}</span>
            </div>
          </div>
          <div class="pcard-meta-list">
            <div class="pcard-meta-item"><i data-lucide="heart-pulse"></i><div><strong>Explanation:</strong> ${p.impact}</div></div>
            <div class="pcard-meta-item"><i data-lucide="factory"></i><div><strong>Typical Sources:</strong> ${p.source}</div></div>
            <div class="pcard-meta-item"><i data-lucide="clock"></i><div><strong>Timestamp:</strong> ${data.lastUpdatedLabel || 'Unavailable'}</div></div>
          </div>
        </div>
      `;
    }).join('');
  },

  _stationPinClass(st) {
    if (st.aqi === null || st.aqi === undefined) return 'unavailable';
    if (st.aqi > 200) return 'very-unhealthy';
    if (st.aqi > 150) return 'unhealthy';
    if (st.aqi > 100) return 'sensitive';
    if (st.aqi > 50) return 'moderate';
    return 'good';
  },

  initCommandMiniMap() {
    const el = document.getElementById('commandMiniMap');
    if (!el || typeof L === 'undefined' || this.commandMiniMap) return;

    this.commandMiniMap = L.map('commandMiniMap', {
      center: [40.7128, -74.0060],
      zoom: 11,
      zoomControl: false,
      attributionControl: false
    });
    this._attachTileLayer(this.commandMiniMap, 'mini', false);
    this.miniMarkersGroup = L.layerGroup().addTo(this.commandMiniMap);

    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => {
        if (this.commandMiniMap && this.activeSection === 'overview') {
          this.commandMiniMap.invalidateSize({ animate: false });
        }
      }).observe(el);
    }
  },

  updateCommandMiniMap(cityData) {
    if (!this.commandMiniMap || !this.miniMarkersGroup) return;
    this.commandMiniMap.setView(cityData.coords, 11);
    this.miniMarkersGroup.clearLayers();

    const stations = cityData.stations || [];
    stations.forEach(st => {
      const pinCls = this._stationPinClass(st);
      const label = st.aqi !== null && st.aqi !== undefined ? st.aqi : 'N/A';
      const icon = L.divIcon({
        className: 'custom-pin-wrapper',
        html: `<div class="custom-station-pin ${pinCls}">${label}</div>`,
        iconSize: [32, 32],
        iconAnchor: [16, 16]
      });
      const marker = L.marker(st.coords, { icon });
      marker.bindPopup(`<strong>${this.escapeHtml(st.name)}</strong><br>AQI: <strong>${label}</strong> (${st.category})`);
      marker.on('click', () => {
        const hud = document.getElementById('commandMapHudStation');
        if (hud) hud.textContent = `${st.name} • AQI ${label}`;
      });
      this.miniMarkersGroup.addLayer(marker);
    });

    const hudSt = document.getElementById('commandMapHudStation');
    const hudWind = document.getElementById('commandMapHudWind');
    const sub = document.getElementById('commandMapSub');
    const online = stations.filter(s => s.aqi !== null);
    if (hudSt) {
      if (online.length) {
        const top = online.reduce((a, b) => (a.aqi >= b.aqi ? a : b));
        hudSt.textContent = `Peak: ${top.name} (AQI ${top.aqi})`;
      } else {
        hudSt.textContent = `${stations.length} station reference nodes`;
      }
    }
    if (hudWind) {
      const w = cityData.weather || {};
      hudWind.textContent = w.windSpeed && w.windSpeed !== 'Unavailable' ? `Wind: ${w.windSpeed} ${w.windDirection || ''}` : 'Wind: N/A';
    }
    if (sub) sub.textContent = `${stations.length} basin sensors • ${cityData.name}`;
  },

  initLeafletMap() {
    const el = document.getElementById('leafletMap');
    if (!el || typeof L === 'undefined' || this.leafletMap) return;

    this.leafletMap = L.map('leafletMap', { center: [40.7128, -74.0060], zoom: 11, zoomControl: false });
    L.control.zoom({ position: 'topright' }).addTo(this.leafletMap);
    this._attachTileLayer(this.leafletMap, 'main', true);

    this.coverageGroup = L.layerGroup().addTo(this.leafletMap);
    this.stationMarkersGroup = L.layerGroup().addTo(this.leafletMap);

    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => {
        if (this.leafletMap && this.activeSection === 'map-view') {
          this.leafletMap.invalidateSize({ animate: false });
        }
      }).observe(el);
    }

    document.getElementById('mapResetViewBtn')?.addEventListener('click', () => {
      if (this.activeCityData) this.leafletMap.flyTo(this.activeCityData.coords, 11, { duration: 0.9 });
    });

    document.querySelectorAll('#mapFilterGroup .filter-pill').forEach(pill => {
      pill.addEventListener('click', () => {
        document.querySelectorAll('#mapFilterGroup .filter-pill').forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        this.mapFilter = pill.getAttribute('data-map-filter');
        if (this.activeCityData) this.renderMapStations(this.activeCityData);
      });
    });

    document.getElementById('toggleWindLayer')?.addEventListener('change', (e) => {
      document.getElementById('mapWindBadge')?.classList.toggle('hidden', !e.target.checked);
    });

    document.getElementById('toggleCoverageRadius')?.addEventListener('change', () => {
      if (this.activeCityData) this.renderMapStations(this.activeCityData);
    });
  },

  updateMapForCity(cityData) {
    if (!this.leafletMap) return;
    this.leafletMap.setView(cityData.coords, 11);
    const windBadge = document.getElementById('mapWindText');
    if (windBadge) {
      const w = cityData.weather || {};
      windBadge.textContent = (w.windSpeed && w.windSpeed !== 'Unavailable')
        ? `Wind: ${w.windSpeed} ${w.windDirection || ''}`
        : 'Wind: Unavailable';
    }
    this.renderMapStations(cityData);
  },

  renderMapStations(cityData) {
    if (!this.stationMarkersGroup || !this.coverageGroup) return;
    this.stationMarkersGroup.clearLayers();
    this.coverageGroup.clearLayers();

    const showRadius = document.getElementById('toggleCoverageRadius')?.checked ?? true;
    const stations = cityData.stations || [];
    const filtered = stations.filter(st => {
      if (this.mapFilter === 'all') return true;
      if (this.mapFilter === 'unavailable') return st.aqi === null || st.status === 'Offline';
      if (st.aqi === null) return false;
      if (this.mapFilter === 'good') return st.aqi <= 50;
      if (this.mapFilter === 'moderate') return st.aqi > 50 && st.aqi <= 100;
      if (this.mapFilter === 'sensitive') return st.aqi > 100;
      return true;
    });

    filtered.forEach(st => {
      const pinCls = this._stationPinClass(st);
      const label = st.aqi !== null && st.aqi !== undefined ? st.aqi : 'N/A';
      const icon = L.divIcon({
        className: 'custom-pin-wrapper',
        html: `<div class="custom-station-pin ${pinCls}">${label}</div>`,
        iconSize: [34, 34],
        iconAnchor: [17, 17]
      });
      const marker = L.marker(st.coords, { icon });
      marker.bindPopup(`
        <strong>${this.escapeHtml(st.name)}</strong><br>
        AQI (${cityData.standard.toUpperCase()}): <strong>${label}</strong> (${st.category})<br>
        PM2.5: ${st.pm25 !== null ? st.pm25 + ' µg/m³' : 'Unavailable'}<br>
        Status: ${st.status}
      `);
      marker.on('click', () => this.displayStationDetail(st, cityData));
      this.stationMarkersGroup.addLayer(marker);

      if (showRadius && st.aqi !== null) {
        const ringColor = this._pinColor(st.aqi);
        const circle = L.circle(st.coords, {
          color: ringColor,
          fillColor: ringColor,
          fillOpacity: 0.11,
          weight: 1.2,
          dashArray: '4,4',
          radius: 2400
        });
        this.coverageGroup.addLayer(circle);
      }
    });

    if (filtered.length > 0) this.displayStationDetail(filtered[0], cityData);
  },

  displayStationDetail(st, cityData) {
    document.getElementById('selectedStationName').textContent = st.name;
    document.getElementById('selectedStationId').textContent = `Node ID: ${st.id} • ${cityData.name}`;
    const badge = document.getElementById('selectedStationAqiBadge');
    badge.className = `aqi-badge ${st.statusClass || 'status-unavailable'}`;
    badge.textContent = st.aqi !== null && st.aqi !== undefined ? `AQI ${st.aqi}` : 'Unavailable';

    document.getElementById('selectedStationCoords').textContent = window.AeroAqiEngine.formatCoords(st.coords);
    document.getElementById('selectedStationHardware').textContent = st.hardware || 'Reference Sensor';
    document.getElementById('selectedStationUpdated').textContent = st.lastUpdated || 'Unavailable';
    document.getElementById('selectedStationStatus').textContent = st.status || 'Unknown';

    const list = document.getElementById('stationMetricsList');
    if (list) {
      if (st.status === 'Offline' || (st.pm25 === null && st.pm10 === null)) {
        list.innerHTML = `<div class="notice-callout"><strong>Unavailable Data:</strong><span>This station has no recent observations (status: ${st.status}).</span></div>`;
      } else {
        list.innerHTML = `
          <div class="station-metric-row"><span>PM2.5</span><strong>${st.pm25 !== null ? st.pm25 + ' µg/m³' : 'Unavailable'}</strong></div>
          <div class="station-metric-row"><span>PM10</span><strong>${st.pm10 !== null ? st.pm10 + ' µg/m³' : 'Unavailable'}</strong></div>
          <div class="station-metric-row"><span>NO₂</span><strong>${st.no2 !== null ? st.no2 + ' ppb' : 'Unavailable'}</strong></div>
          <div class="station-metric-row"><span>O₃</span><strong>${st.o3 !== null ? st.o3 + ' ppb' : 'Unavailable'}</strong></div>
        `;
      }
    }
  },

  bindStationDirectoryControls() {
    document.getElementById('stationSearchInput')?.addEventListener('input', () => this.renderStationsDirectory());
    document.getElementById('stationCityFilter')?.addEventListener('change', () => this.renderStationsDirectory());
    document.getElementById('stationStatusFilter')?.addEventListener('change', () => this.renderStationsDirectory());
  },

  renderStationsDirectory() {
    const grid = document.getElementById('stationsDirectoryGrid');
    const countBadge = document.getElementById('stationsCountBadge');
    if (!grid) return;

    const query = (document.getElementById('stationSearchInput')?.value || '').trim().toLowerCase();
    const cityFilter = document.getElementById('stationCityFilter')?.value || 'all';
    const statusFilter = document.getElementById('stationStatusFilter')?.value || 'all';

    const allStations = [];
    const cityIds = cityFilter === 'current' ? [this.currentCityId] : Object.keys(window.AERO_DEMO_CITIES);
    cityIds.forEach(cid => {
      const c = (cid === this.currentCityId && this.activeCityData)
        ? this.activeCityData
        : window.AeroDataService.buildLocalCityTelemetry(cid, this.settings.aqiStandard);
      (c.stations || []).forEach(st => {
        allStations.push({ ...st, cityId: c.id, cityName: c.name, country: c.country });
      });
    });

    const filtered = allStations.filter(st => {
      const matchQ = !query || st.name.toLowerCase().includes(query) || st.id.toLowerCase().includes(query) || st.cityName.toLowerCase().includes(query) || (st.hardware || '').toLowerCase().includes(query);
      const matchS = statusFilter === 'all' || st.status === statusFilter;
      return matchQ && matchS;
    });

    if (countBadge) countBadge.textContent = `${filtered.length} Station${filtered.length === 1 ? '' : 's'}`;
    if (filtered.length === 0) {
      grid.innerHTML = `<div class="card"><p class="text-muted">No monitoring stations match your search or filters.</p></div>`;
      return;
    }

    grid.innerHTML = filtered.map(st => {
      const isOff = st.status === 'Offline' || st.aqi === null;
      return `
        <div class="card station-card ${isOff ? 'is-offline' : ''}">
          <div>
            <div class="card-header" style="margin-bottom:10px;">
              <div>
                <h3 class="card-title" style="font-size:15px;">${this.escapeHtml(st.name)}</h3>
                <span class="card-sub">${st.cityName}, ${st.country} • <span class="mono-num">${st.id}</span></span>
              </div>
              <span class="aqi-badge ${st.statusClass}">${isOff ? 'Unavailable' : `AQI ${st.aqi}`}</span>
            </div>
            <div style="font-size:12px; color:var(--ap-muted); display:flex; flex-direction:column; gap:4px; margin-bottom:12px;">
              <span><strong>Coordinates:</strong> <span class="mono-num">${window.AeroAqiEngine.formatCoords(st.coords)}</span></span>
              <span><strong>Status:</strong> ${st.status} • <strong>Updated:</strong> <span class="mono-num">${st.lastUpdated}</span></span>
              <span><strong>Hardware:</strong> ${st.hardware}</span>
            </div>
            ${isOff ? `
              <div class="notice-callout"><strong>No Recent Observations</strong><span>Station telemetry is currently unavailable or offline.</span></div>
            ` : `
              <div class="station-mini-metrics">
                <div class="station-mini-cell"><span>PM2.5</span><strong>${st.pm25 ?? 'N/A'}</strong></div>
                <div class="station-mini-cell"><span>PM10</span><strong>${st.pm10 ?? 'N/A'}</strong></div>
                <div class="station-mini-cell"><span>NO₂</span><strong>${st.no2 ?? 'N/A'}</strong></div>
                <div class="station-mini-cell"><span>O₃</span><strong>${st.o3 ?? 'N/A'}</strong></div>
              </div>
            `}
          </div>
          <button class="btn btn-secondary btn-sm w-full view-station-history-btn" data-station-id="${st.id}" data-city-id="${st.cityId}">
            <i data-lucide="line-chart"></i> View Historical Series
          </button>
        </div>
      `;
    }).join('');

    grid.querySelectorAll('.view-station-history-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const sid = btn.getAttribute('data-station-id');
        const cid = btn.getAttribute('data-city-id');
        const st = filtered.find(s => s.id === sid && s.cityId === cid);
        if (st) this.openStationHistoryModal(st);
      });
    });

    if (window.lucide) window.lucide.createIcons();
  },

  _chartThemeOptions(yUnit = '') {
    const isLight = this.theme === 'light';
    const tickClr = isLight ? '#46524c' : '#9fb5b2';
    const gridClr = isLight ? 'rgba(34, 52, 44, 0.10)' : 'rgba(214, 238, 233, 0.09)';
    const tipBg = isLight ? '#f4f1ea' : '#0f1f2b';
    const tipInk = isLight ? '#1e2320' : '#f3f7f6';
    const tipBorder = isLight ? 'rgba(9, 100, 79, 0.25)' : 'rgba(94, 234, 212, 0.30)';

    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          position: 'top',
          align: 'end',
          labels: { color: tickClr, boxWidth: 11, usePointStyle: true, padding: 14 }
        },
        tooltip: {
          backgroundColor: tipBg,
          titleColor: tipInk,
          bodyColor: tickClr,
          borderColor: tipBorder,
          borderWidth: 1,
          padding: 10,
          cornerRadius: 10
        }
      },
      scales: {
        x: { grid: { color: gridClr }, ticks: { color: tickClr } },
        y: {
          beginAtZero: true,
          grid: { color: gridClr },
          ticks: { color: tickClr, callback: v => (yUnit ? `${v} ${yUnit}` : v) }
        }
      }
    };
  },

  _makeGradient(canvas, r, g, b) {
    const ctx = canvas.getContext('2d');
    const grad = ctx.createLinearGradient(0, 0, 0, 260);
    grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.28)`);
    grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.0)`);
    return grad;
  },

  openStationHistoryModal(st) {
    const modal = document.getElementById('stationModalBackdrop');
    const title = document.getElementById('stationModalTitle');
    const sub = document.getElementById('stationModalSub');
    const unavailBox = document.getElementById('stationModalUnavailable');
    const canvas = document.getElementById('stationHistoryChart');
    if (!modal || !canvas) return;

    title.textContent = st.name;
    sub.textContent = `${st.cityName} (${st.id}) • ${window.AeroAqiEngine.formatCoords(st.coords)}`;
    modal.classList.remove('hidden');

    if (this.charts.stationHistory) {
      this.charts.stationHistory.destroy();
      this.charts.stationHistory = null;
    }

    if (st.status === 'Offline' || st.aqi === null) {
      canvas.parentElement.classList.add('hidden');
      unavailBox.classList.remove('hidden');
      unavailBox.innerHTML = `<strong>Historical Feed Unavailable:</strong><span>Station ${st.id} is marked ${st.status} with last heartbeat at ${st.lastUpdated}. No recent observations are plotted.</span>`;
      return;
    }

    canvas.parentElement.classList.remove('hidden');
    unavailBox.classList.add('hidden');

    const labels = ['00:00', '04:00', '08:00', '12:00', '16:00', '20:00', 'Latest'];
    const factors = [0.88, 0.84, 1.06, 1.02, 0.96, 1.04, 1.0];
    const series = factors.map(f => Math.max(5, Math.round(st.aqi * f)));
    const stroke = this.theme === 'light' ? '#09644f' : '#2dd4bf';

    this.charts.stationHistory = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: [{
          label: `Station Simulated AQI (${this.settings.aqiStandard.toUpperCase()})`,
          data: series,
          borderColor: stroke,
          backgroundColor: this._makeGradient(canvas, 13, 148, 136),
          fill: true,
          tension: 0.34,
          pointRadius: 4,
          pointBackgroundColor: stroke
        }]
      },
      options: this._chartThemeOptions()
    });
  },

  bindAnalyticsControls() {
    document.querySelectorAll('.timeframe-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        document.querySelectorAll('.timeframe-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this.activeRange = btn.getAttribute('data-range');
        await this.renderAnalyticsCharts(this.activeRange);
      });
    });
  },

  async renderAnalyticsCharts(range = '24h') {
    if (typeof Chart === 'undefined') return;
    Chart.defaults.font.family = "'Manrope', sans-serif";

    this._analyticsRequestSeq = (this._analyticsRequestSeq || 0) + 1;
    const reqSeq = this._analyticsRequestSeq;
    if (this._analyticsAbortController) {
      try { this._analyticsAbortController.abort(); } catch (_) {}
    }
    this._analyticsAbortController = new AbortController();

    const payload = await window.AeroDataService.getHistoryAndForecast(this.currentCityId, range, this.settings.aqiStandard, {
      signal: this._analyticsAbortController.signal
    });
    if (reqSeq !== this._analyticsRequestSeq || payload?._aborted) return;
    const dbHist = payload.database_history;
    const useDbSeries = Boolean(
      window.AeroDataService.mode === 'flask-live' &&
      dbHist &&
      dbHist.data_mode === 'database_observed' &&
      Array.isArray(dbHist.aqi) &&
      dbHist.aqi.length >= 2
    );
    const hist = useDbSeries
      ? {
          ...(payload.historical || {}),
          labels: dbHist.labels,
          aqi: dbHist.aqi,
          pm25: dbHist.pm25,
          pm10: dbHist.pm10,
          source: `Neon PostgreSQL Observed Readings (${dbHist.count} UTC records)`,
          data_mode: 'database_observed'
        }
      : (payload.historical || {});
    const fc = payload.forecast || {};

    document.getElementById('analyticsSubtitle').textContent = `${payload.city_name || this.currentCityId} • Historical observations strictly separated from 24h projections`;
    document.getElementById('histChartSource').textContent = hist.source || 'Unavailable';
    document.getElementById('forecastChartSource').textContent = `${fc.source || 'Unavailable'} • Horizon: ${fc.horizon_hours || 24}h • Generated: ${fc.generated_at ? fc.generated_at.slice(0, 16).replace('T', ' ') + ' UTC' : 'N/A'}`;
    document.getElementById('forecastDisclosureBox').textContent = fc.uncertainty_note || 'Forecast unavailable.';
    document.getElementById('forecastModePill').textContent = fc.data_mode === 'forecast' ? 'MODEL FORECAST' : (fc.data_mode === 'demo_forecast' ? 'DEMO FORECAST' : 'UNAVAILABLE');

    const validHistAqi = (hist.aqi || []).filter(v => v !== null && v !== undefined);
    const meanAqi = validHistAqi.length ? Math.round(validHistAqi.reduce((a, b) => a + b, 0) / validHistAqi.length) : null;
    const validPm25 = (hist.pm25 || []).filter(v => v !== null && v !== undefined);
    const peakPm25 = validPm25.length ? Math.max(...validPm25) : null;
    const validFcAqi = (fc.aqi || []).filter(v => v !== null && v !== undefined);
    const fcPeak = validFcAqi.length ? Math.max(...validFcAqi) : null;

    document.getElementById('kpiAvgAqi').textContent = meanAqi !== null ? meanAqi : 'Unavailable';
    document.getElementById('kpiAvgCaption').textContent = `${range} observed window (${this.settings.aqiStandard.toUpperCase()})`;
    document.getElementById('kpiPeakPm25').textContent = peakPm25 !== null ? peakPm25 : 'Unavailable';
    document.getElementById('kpiPmCaption').textContent = 'WHO 24h reference: 15 µg/m³';
    document.getElementById('kpiForecastPeak').textContent = fcPeak !== null ? fcPeak : 'Unavailable';
    document.getElementById('kpiFcCaption').textContent = fc.data_mode === 'forecast' ? 'Open-Meteo +24h horizon' : 'Illustrative demo horizon';
    document.getElementById('kpiPrimaryEmission').textContent = this.activeCityData?.primaryPollutant || 'Unavailable';
    document.getElementById('kpiDriverCaption').textContent = `Active city: ${this.activeCityData?.name || ''}`;

    ['historicalAqi', 'forecastAqi', 'pmTrend', 'diurnalCycle', 'subIndexBreakdown'].forEach(k => {
      if (this.charts[k]) { this.charts[k].destroy(); this.charts[k] = null; }
    });

    const isLight = this.theme === 'light';
    const coralStroke = isLight ? '#a43c27' : '#ff9177';
    const tealStroke = isLight ? '#09644f' : '#5eead4';
    const skyStroke = isLight ? '#0369a1' : '#7dd3fc';
    const ochreStroke = isLight ? '#996300' : '#f1be58';

    const ctxHist = document.getElementById('historicalAqiChart');
    if (ctxHist) {
      this.charts.historicalAqi = new Chart(ctxHist, {
        type: 'line',
        data: {
          labels: hist.labels || [],
          datasets: [{
            label: `Observed AQI (${this.settings.aqiStandard.toUpperCase()})`,
            data: hist.aqi || [],
            borderColor: skyStroke,
            backgroundColor: this._makeGradient(ctxHist, 14, 165, 233),
            fill: true,
            tension: 0.34,
            pointRadius: 3.5,
            pointBackgroundColor: skyStroke,
            spanGaps: false
          }]
        },
        options: this._chartThemeOptions()
      });
    }

    const ctxFc = document.getElementById('forecastAqiChart');
    if (ctxFc) {
      this.charts.forecastAqi = new Chart(ctxFc, {
        type: 'line',
        data: {
          labels: fc.labels || [],
          datasets: [
            { label: 'Upper Uncertainty Bound', data: fc.upper || [], borderColor: 'rgba(13, 148, 136, 0.32)', borderDash: [4, 4], pointRadius: 0, fill: false, spanGaps: false },
            { label: fc.data_mode === 'forecast' ? 'Forecast AQI' : 'Demo Projection AQI', data: fc.aqi || [], borderColor: tealStroke, backgroundColor: 'rgba(13, 148, 136, 0.16)', borderDash: [6, 3], fill: '-1', tension: 0.34, pointRadius: 3.5, pointBackgroundColor: tealStroke, spanGaps: false },
            { label: 'Lower Uncertainty Bound', data: fc.lower || [], borderColor: 'rgba(13, 148, 136, 0.32)', borderDash: [4, 4], pointRadius: 0, backgroundColor: 'rgba(13, 148, 136, 0.08)', fill: '-1', spanGaps: false }
          ]
        },
        options: this._chartThemeOptions()
      });
    }

    const ctxPm = document.getElementById('pmTrendChart');
    if (ctxPm) {
      this.charts.pmTrend = new Chart(ctxPm, {
        type: 'line',
        data: {
          labels: hist.labels || [],
          datasets: [
            { label: 'PM2.5 (µg/m³)', data: hist.pm25 || [], borderColor: coralStroke, backgroundColor: this._makeGradient(ctxPm, 164, 60, 39), fill: true, tension: 0.34, spanGaps: false },
            { label: 'PM10 (µg/m³)', data: hist.pm10 || [], borderColor: ochreStroke, fill: false, tension: 0.34, spanGaps: false }
          ]
        },
        options: this._chartThemeOptions('µg/m³')
      });
    }

    const ctxDiu = document.getElementById('diurnalCycleChart');
    if (ctxDiu) {
      this.charts.diurnalCycle = new Chart(ctxDiu, {
        type: 'bar',
        data: {
          labels: hist.diurnal_labels || [],
          datasets: [{
            label: 'PM2.5 (µg/m³)',
            data: hist.diurnal_pm25 || [],
            backgroundColor: isLight ? 'rgba(9, 100, 79, 0.78)' : 'rgba(45, 212, 191, 0.75)',
            borderColor: tealStroke,
            borderWidth: 1,
            borderRadius: 6
          }]
        },
        options: this._chartThemeOptions('µg/m³')
      });
    }

    const ctxSub = document.getElementById('subIndexBreakdownChart');
    if (ctxSub) {
      const cityData = this.activeCityData || window.AeroDataService.buildLocalCityTelemetry(this.currentCityId, this.settings.aqiStandard);
      const std = cityData.standard || this.settings.aqiStandard || 'epa';
      const stdMeta = window.AeroAqiEngine.standardMeta(std);
      const subPill = document.getElementById('subIndexStandardPill');
      const subSub = document.getElementById('subIndexChartSub');
      if (subPill) subPill.textContent = stdMeta.unit;
      if (subSub) subSub.textContent = `${cityData.name} • Sub-index contribution under ${stdMeta.label}`;

      const order = ['pm25', 'pm10', 'no2', 'so2', 'co', 'o3'];
      const subLabels = ['PM2.5', 'PM10', 'NO₂', 'SO₂', 'CO', 'O₃'];
      const subValues = order.map(k => {
        const v = cityData.subIndices ? cityData.subIndices[k] : undefined;
        return (v !== null && v !== undefined) ? v : null;
      });
      const subColors = subValues.map(v =>
        v !== null ? window.AeroAqiEngine.classify(v, std).color : '#64748b'
      );

      this.charts.subIndexBreakdown = new Chart(ctxSub, {
        type: 'bar',
        data: {
          labels: subLabels,
          datasets: [{
            label: `Sub-Index (${stdMeta.unit})`,
            data: subValues,
            backgroundColor: subColors,
            borderRadius: 6
          }]
        },
        options: this._chartThemeOptions()
      });
    }
  },

  _applyCopilotStatusUI({ state, model = null, bannerMessage = null }) {
    const badge = document.getElementById('copilotEngineBadge');
    const banner = document.getElementById('chatModeBanner');
    const bannerText = document.getElementById('chatModeBannerText');

    if (badge) {
      if (state === 'live') {
        badge.className = 'data-mode-pill live';
        badge.textContent = `LIVE GEMINI • ${model || 'ACTIVE'}`;
      } else if (state === 'configured') {
        badge.className = 'data-mode-pill historical';
        badge.textContent = `GEMINI READY • ${model || 'CONFIGURED'}`;
      } else if (state === 'rate_limited') {
        badge.className = 'data-mode-pill warning';
        badge.textContent = 'RATE LIMITED';
      } else if (state === 'service_unavailable') {
        badge.className = 'data-mode-pill unavailable';
        badge.textContent = 'SERVICE UNAVAILABLE';
      } else if (state === 'error') {
        badge.className = 'data-mode-pill warning';
        badge.textContent = 'GEMINI ERROR';
      } else {
        badge.className = 'data-mode-pill demo';
        badge.textContent = 'DEMO MODE';
      }
    }

    if (banner && bannerText) {
      banner.classList.remove('is-error', 'is-unavailable');
      if (state === 'live' || state === 'configured') {
        banner.classList.add('hidden');
      } else if (state === 'rate_limited' || state === 'error') {
        banner.classList.remove('hidden');
        banner.classList.add('is-error');
        bannerText.textContent = bannerMessage || 'Gemini request failed.';
      } else if (state === 'service_unavailable') {
        banner.classList.remove('hidden');
        banner.classList.add('is-unavailable');
        bannerText.textContent = bannerMessage || 'Gemini service is temporarily unavailable (HTTP 503).';
      } else {
        banner.classList.remove('hidden');
        bannerText.textContent = bannerMessage || 'DEMO MODE — Running AeroPulse offline demonstration assistant.';
      }
    }
  },

  async refreshCopilotStatus(prefetchedCaps = null) {
    if (window.AeroDataService?.mode === 'demo') {
      this._applyCopilotStatusUI({
        state: 'demo',
        bannerMessage: 'DEMO MODE — Local offline mode active. Switch Telemetry Data Source in Settings to use the Flask backend.'
      });
      return;
    }

    const caps = prefetchedCaps || await window.AeroDataService.getCapabilities();
    if (!caps) {
      this._applyCopilotStatusUI({
        state: 'service_unavailable',
        bannerMessage: 'SERVICE UNAVAILABLE — Cannot reach Flask backend /health right now.'
      });
      return;
    }

    const c = caps.capabilities || {};
    const geminiConfigured = Boolean(c.gemini_configured);
    const geminiVerified = Boolean(c.gemini_verified);
    const geminiStatus = c.gemini_status || (geminiConfigured ? 'unverified' : 'demo');
    const geminiModel = c.gemini_model;

    if (!geminiConfigured || geminiStatus === 'demo') {
      this._applyCopilotStatusUI({
        state: 'demo',
        bannerMessage: 'DEMO MODE — No Gemini provider configured on the Flask backend. Set GEMINI_API_KEY in .env to enable Gemini.'
      });
      return;
    }

    if (geminiStatus === 'rate_limited') {
      this._applyCopilotStatusUI({
        state: 'rate_limited',
        model: geminiModel,
        bannerMessage: c.gemini_last_error || 'RATE LIMITED (HTTP 429) — Gemini quota or rate limit reached.'
      });
      return;
    }

    if (geminiStatus === 'service_unavailable') {
      this._applyCopilotStatusUI({
        state: 'service_unavailable',
        model: geminiModel,
        bannerMessage: c.gemini_last_error || 'SERVICE UNAVAILABLE (HTTP 503) — Gemini is temporarily unavailable.'
      });
      return;
    }

    if (geminiStatus === 'auth_error' || geminiStatus === 'timeout' || geminiStatus === 'error' || geminiStatus === 'provider_config_error') {
      this._applyCopilotStatusUI({
        state: 'error',
        model: geminiModel,
        bannerMessage: c.gemini_last_error || 'Gemini reported an upstream configuration or connection error.'
      });
      return;
    }

    this._applyCopilotStatusUI({
      state: geminiVerified && geminiStatus === 'live' ? 'live' : 'configured',
      model: geminiModel
    });
  },

  bindAssistantChat() {
    const form = document.getElementById('chatForm');
    const input = document.getElementById('chatInput');
    const clearBtn = document.getElementById('clearChatHistoryBtn');
    const historyEl = document.getElementById('chatHistory');
    if (!form || !input) return;

    const autoSize = () => {
      input.style.height = 'auto';
      input.style.height = `${Math.min(input.scrollHeight, 110)}px`;
    };
    input.addEventListener('input', autoSize);

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (this.chatIsBusy) return;
      const msg = input.value.trim();
      if (!msg) return;
      input.value = '';
      autoSize();
      await this.handleUserChatMessage(msg);
    });

    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        form.dispatchEvent(new Event('submit'));
      }
    });

    document.querySelectorAll('.suggestion-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        if (this.chatIsBusy) return;
        this.handleUserChatMessage(chip.getAttribute('data-prompt'));
      });
    });

    // Event delegation for Copy, Regenerate, and Retry buttons inside chat history
    historyEl?.addEventListener('click', async (e) => {
      const actionBtn = e.target.closest('.msg-action-btn');
      if (!actionBtn) return;
      const action = actionBtn.getAttribute('data-action');
      if (action === 'copy') {
        const msgNode = actionBtn.closest('.chat-message');
        const raw = msgNode?.getAttribute('data-raw') || msgNode?.querySelector('.message-text')?.innerText || '';
        try {
          await navigator.clipboard.writeText(raw);
          this.showToast('Response copied to clipboard.', 'success');
        } catch (_) {
          this.showToast('Clipboard permission unavailable.', 'warning');
        }
      } else if (action === 'regenerate' || action === 'retry') {
        if (this.chatIsBusy) return;
        await this.regenerateLastChatReply(actionBtn.closest('.chat-message'));
      }
    });

    clearBtn?.addEventListener('click', () => {
      this.clearCopilotSession(true);
    });
  },

  clearCopilotSession(showFeedback = true) {
    this.chatMessages = [];
    this.chatSessionId = `ap-sess-${Math.random().toString(36).slice(2, 10)}`;
    try { localStorage.removeItem('aeropulse_chat_session'); } catch (_) { /* ignore */ }
    this.renderCopilotWelcome();
    if (showFeedback) this.showToast('Conversation cleared.', 'info');
  },

  _saveChatSessionIfEnabled() {
    if (!this.settings.saveChatSession) return;
    try {
      localStorage.setItem('aeropulse_chat_session', JSON.stringify({
        sessionId: this.chatSessionId,
        messages: this.chatMessages.slice(-24)
      }));
    } catch (_) { /* ignore */ }
  },

  restoreOrRenderWelcomeChat() {
    this.syncChatSuggestionsVisibility();
    if (this.settings.saveChatSession) {
      try {
        const raw = localStorage.getItem('aeropulse_chat_session');
        if (raw) {
          const parsed = JSON.parse(raw);
          if (parsed && Array.isArray(parsed.messages) && parsed.messages.length > 0) {
            this.chatSessionId = parsed.sessionId || this.chatSessionId;
            this.chatMessages = parsed.messages.slice(-24);
            this.renderCopilotWelcome();
            const historyEl = document.getElementById('chatHistory');
            if (historyEl) {
              this.chatMessages.forEach(m => {
                if (m.role === 'user') {
                  historyEl.insertAdjacentHTML('beforeend', `
                    <div class="chat-message user">
                      <div class="message-avatar"><i data-lucide="user"></i></div>
                      <div class="message-body">
                        <div class="message-sender">You</div>
                        <div class="message-text">${this.escapeHtml(m.content)}</div>
                      </div>
                    </div>
                  `);
                } else {
                  const msgEl = document.createElement('div');
                  msgEl.className = 'chat-message assistant';
                  msgEl.setAttribute('data-has-turn', 'true');
                  msgEl.setAttribute('data-raw', m.content || '');
                  msgEl.innerHTML = `
                    <div class="message-avatar"><i data-lucide="sparkles"></i></div>
                    <div class="message-body">
                      <div class="message-sender">AeroPulse AI Air Copilot • Restored Session</div>
                      <div class="message-text">${this.formatSafeMarkdown(m.content)}</div>
                      <div class="message-actions">
                        <button type="button" class="msg-action-btn" data-action="copy" title="Copy response"><i data-lucide="copy"></i> Copy</button>
                      </div>
                    </div>
                  `;
                  historyEl.appendChild(msgEl);
                }
              });
              this._refreshRegenerateButtons();
              historyEl.scrollTop = historyEl.scrollHeight;
              if (window.lucide) window.lucide.createIcons();
              return;
            }
          }
        }
      } catch (_) { /* ignore */ }
    }
    this.renderCopilotWelcome();
  },

  syncChatSuggestionsVisibility() {
    const wrap = document.getElementById('chatSuggestionsWrap');
    if (wrap) wrap.classList.toggle('hidden', !this.settings.showSuggestions);
  },

  renderCopilotWelcome() {
    const history = document.getElementById('chatHistory');
    if (!history) return;
    const c = this.activeCityData || window.AeroDataService.buildLocalCityTelemetry(this.currentCityId, this.settings.aqiStandard);
    history.innerHTML = `
      <div class="chat-message assistant">
        <div class="message-avatar"><i data-lucide="sparkles"></i></div>
        <div class="message-body">
          <div class="message-sender">AeroPulse AI Air Copilot</div>
          <div class="message-text">
            Hi! I'm your conversational environmental &amp; AI assistant.<br><br>
            Ask me anything—everyday questions, city comparisons, pollutants, or current telemetry for <strong>${this.escapeHtml(c.name)}</strong> (${c.data_mode.toUpperCase()} • ${c.lastUpdatedLabel} • ${c.standard.toUpperCase()} AQI <strong>${c.aqi ?? 'Unavailable'}</strong>).
          </div>
        </div>
      </div>
    `;
    if (window.lucide) window.lucide.createIcons();
  },

  _refreshRegenerateButtons() {
    const historyEl = document.getElementById('chatHistory');
    if (!historyEl) return;
    historyEl.querySelectorAll('[data-action="regenerate"]').forEach(btn => btn.remove());
    const assistantBubbles = historyEl.querySelectorAll('.chat-message.assistant:not(.is-error)[data-has-turn="true"]');
    const last = assistantBubbles[assistantBubbles.length - 1];
    const actionsRow = last?.querySelector('.message-actions');
    if (actionsRow) {
      actionsRow.insertAdjacentHTML('beforeend', `<button type="button" class="msg-action-btn" data-action="regenerate" title="Regenerate response"><i data-lucide="rotate-cw"></i> Regenerate</button>`);
      if (window.lucide) window.lucide.createIcons();
    }
  },

  async regenerateLastChatReply(clickedBubble) {
    if (!this.chatMessages.length) return;
    const remainingSec = Math.ceil((this._chatCooldownUntil - Date.now()) / 1000);
    if (remainingSec > 0) {
      this.showToast(`Please wait ${remainingSec}s before retrying to avoid rapid repeated API calls.`, 'warning');
      return;
    }
    // Find last user prompt in session history
    let lastUserIdx = -1;
    for (let i = this.chatMessages.length - 1; i >= 0; i--) {
      if (this.chatMessages[i].role === 'user') {
        lastUserIdx = i;
        break;
      }
    }
    if (lastUserIdx === -1) return;
    const promptToRetry = this.chatMessages[lastUserIdx].content;
    // Trim history back to before that user turn (removing prior assistant response if present)
    this.chatMessages = this.chatMessages.slice(0, lastUserIdx);
    if (clickedBubble) clickedBubble.remove();
    await this.handleUserChatMessage(promptToRetry, { appendUserBubble: false });
  },

  async handleUserChatMessage(userText, opts = { appendUserBubble: true }) {
    const cleanText = (userText || '').trim();
    if (!cleanText || this.chatIsBusy) return;
    const remainingSec = Math.ceil((this._chatCooldownUntil - Date.now()) / 1000);
    if (remainingSec > 0) {
      this.showToast(`Please wait ${remainingSec}s before sending another request.`, 'warning');
      return;
    }

    const historyEl = document.getElementById('chatHistory');
    const typing = document.getElementById('typingIndicator');
    const sendBtn = document.getElementById('sendBtn');

    this.chatIsBusy = true;
    if (sendBtn) sendBtn.disabled = true;

    if (opts.appendUserBubble !== false) {
      historyEl.insertAdjacentHTML('beforeend', `
        <div class="chat-message user">
          <div class="message-avatar"><i data-lucide="user"></i></div>
          <div class="message-body">
            <div class="message-sender">You</div>
            <div class="message-text">${this.escapeHtml(cleanText)}</div>
          </div>
        </div>
      `);
    }

    typing.classList.remove('hidden');
    historyEl.scrollTop = historyEl.scrollHeight;
    if (window.lucide) window.lucide.createIcons();

    const priorHistory = this.chatMessages.slice(-12);
    const res = await window.AeroDataService.sendChatMessage(
      cleanText,
      this.currentCityId,
      this.settings.aqiStandard,
      priorHistory,
      this.chatSessionId
    );

    typing.classList.add('hidden');
    this.chatIsBusy = false;
    if (sendBtn) sendBtn.disabled = false;

    const isError = res.mode === 'error' || res.ok === false;
    if (res.mode === 'gemini') {
      this._chatCooldownUntil = 0;
      this._applyCopilotStatusUI({ state: 'live', model: res.model });
    } else if (isError) {
      const isRateLimited = res.httpStatus === 429 || res.error_code === 'rate_limit';
      const isServiceUnavailable = res.httpStatus === 503 || res.error_code === 'service_unavailable' || res.error_code === 'backend_unreachable';
      const cooldownMs = isRateLimited ? 10000 : 4000;
      this._chatCooldownUntil = Date.now() + cooldownMs;

      if (isRateLimited) {
        this._applyCopilotStatusUI({
          state: 'rate_limited',
          model: res.model,
          bannerMessage: `RATE LIMITED (HTTP 429): ${res.error || 'Gemini rate limit or quota reached.'}`
        });
      } else if (isServiceUnavailable) {
        this._applyCopilotStatusUI({
          state: 'service_unavailable',
          model: res.model,
          bannerMessage: `SERVICE UNAVAILABLE (HTTP 503): ${res.error || 'Gemini service is temporarily unavailable.'}`
        });
      } else {
        this._applyCopilotStatusUI({
          state: 'error',
          model: res.model,
          bannerMessage: res.error || 'Gemini request failed.'
        });
      }
    } else {
      this._chatCooldownUntil = 0;
      this._applyCopilotStatusUI({
        state: 'demo',
        bannerMessage: 'DEMO MODE — Backend explicitly returned offline demonstration response.'
      });
    }

    if (isError) {
      // Save user prompt in history so Retry works seamlessly without duplicating user bubble
      this.chatMessages.push({ role: 'user', content: cleanText });
      const retryBtn = res.retryable !== false
        ? `<button type="button" class="msg-action-btn" data-action="retry"><i data-lucide="rotate-cw"></i> Retry</button>`
        : '';
      historyEl.insertAdjacentHTML('beforeend', `
        <div class="chat-message assistant is-error">
          <div class="message-avatar"><i data-lucide="alert-triangle"></i></div>
          <div class="message-body">
            <div class="message-sender">AeroPulse AI Air Copilot • Service Notice</div>
            <div class="message-text">${this.escapeHtml(res.error || 'Could not reach the AI assistant right now.')}</div>
            <div class="message-actions">${retryBtn}</div>
          </div>
        </div>
      `);
      historyEl.scrollTop = historyEl.scrollHeight;
      if (window.lucide) window.lucide.createIcons();
      return;
    }

    // Record clean multi-turn history (bounded to 24 messages locally)
    this.chatMessages.push({ role: 'user', content: cleanText });
    this.chatMessages.push({ role: 'assistant', content: res.reply });
    if (this.chatMessages.length > 24) {
      this.chatMessages = this.chatMessages.slice(-24);
    }
    this._saveChatSessionIfEnabled();

    const formattedReply = this.formatSafeMarkdown(res.reply);
    const noticeLine = res.notice ? `<div class="form-caption" style="margin-top:8px;"><em>${this.escapeHtml(res.notice)}</em></div>` : '';
    const senderTag = res.mode === 'gemini' ? res.model : `${res.model || 'Demo AI'} • Demo Mode`;

    const msgEl = document.createElement('div');
    msgEl.className = 'chat-message assistant';
    msgEl.setAttribute('data-has-turn', 'true');
    msgEl.setAttribute('data-raw', res.reply || '');
    msgEl.innerHTML = `
      <div class="message-avatar"><i data-lucide="sparkles"></i></div>
      <div class="message-body">
        <div class="message-sender">AeroPulse AI Air Copilot • ${this.escapeHtml(senderTag)}</div>
        <div class="message-text">${formattedReply}${noticeLine}</div>
        <div class="message-actions">
          <button type="button" class="msg-action-btn" data-action="copy" title="Copy response"><i data-lucide="copy"></i> Copy</button>
        </div>
      </div>
    `;
    historyEl.appendChild(msgEl);
    this._refreshRegenerateButtons();
    historyEl.scrollTop = historyEl.scrollHeight;
    if (window.lucide) window.lucide.createIcons();
  },

  formatSafeMarkdown(text) {
    const raw = String(text || '').replace(/\r\n/g, '\n');
    // Extract fenced code blocks safely before inline markdown parsing
    const codeBlocks = [];
    const withPlaceholders = raw.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
      const idx = codeBlocks.length;
      const langBadge = lang ? `<span class="code-lang">${this.escapeHtml(lang)}</span>` : '';
      codeBlocks.push(`<pre class="chat-code-block">${langBadge}<code>${this.escapeHtml(code.replace(/\n$/, ''))}</code></pre>`);
      return `\u0000CODEBLOCK_${idx}\u0000`;
    });

    const formatInline = (line) => {
      let s = this.escapeHtml(line);
      s = s.replace(/`([^`]+)`/g, '<code class="chat-inline-code">$1</code>');
      s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/\*([^*\n]+)\*/g, '<em>$1</em>');
      s = s.replace(/_([^_\n]+)_/g, '<em>$1</em>');
      return s;
    };

    const lines = withPlaceholders.split('\n');
    const htmlParts = [];
    let listType = null;
    const closeList = () => {
      if (listType) {
        htmlParts.push(`</${listType}>`);
        listType = null;
      }
    };

    for (const line of lines) {
      const trimmed = line.trim();
      const cbMatch = trimmed.match(/^\u0000CODEBLOCK_(\d+)\u0000$/);
      if (cbMatch) {
        closeList();
        htmlParts.push(codeBlocks[Number(cbMatch[1])]);
        continue;
      }
      if (!trimmed) {
        closeList();
        continue;
      }
      const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (headingMatch) {
        closeList();
        const lvl = Math.min(4, Math.max(3, headingMatch[1].length + 1));
        htmlParts.push(`<h${lvl} class="chat-heading">${formatInline(headingMatch[2])}</h${lvl}>`);
        continue;
      }
      const ulMatch = trimmed.match(/^(?:[-*•])\s+(.+)$/);
      if (ulMatch) {
        if (listType !== 'ul') {
          closeList();
          listType = 'ul';
          htmlParts.push('<ul class="chat-list">');
        }
        htmlParts.push(`<li>${formatInline(ulMatch[1])}</li>`);
        continue;
      }
      const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
      if (olMatch) {
        if (listType !== 'ol') {
          closeList();
          listType = 'ol';
          htmlParts.push('<ol class="chat-list">');
        }
        htmlParts.push(`<li>${formatInline(olMatch[1])}</li>`);
        continue;
      }
      closeList();
      htmlParts.push(`<p class="chat-para">${formatInline(trimmed)}</p>`);
    }
    closeList();
    return htmlParts.join('');
  },

  bindHealthTabs() {
    document.querySelectorAll('.demo-tab').forEach(tab => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('.demo-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        this.activeHealthTab = tab.getAttribute('data-tab');
        this.renderHealthProfile(this.activeHealthTab);
      });
    });
  },

  renderHealthProfile(groupKey = 'general') {
    const container = document.getElementById('healthProfileCard');
    const alertBanner = document.getElementById('familyPollutionAlertBanner');
    if (!container) return;
    const city = this.activeCityData || window.AeroDataService.buildLocalCityTelemetry(this.currentCityId, this.settings.aqiStandard);
    const aqi = city.aqi;
    const isClean = aqi !== null && aqi <= 50;

    if (alertBanner) {
      if (aqi !== null && aqi > this.settings.alertThreshold) {
        alertBanner.classList.remove('hidden');
        alertBanner.innerHTML = `<strong>High Pollution Awareness (${city.name}):</strong><span>Current ${city.standard.toUpperCase()} AQI is <strong>${aqi}</strong> (${city.status}), exceeding your ${this.settings.alertThreshold} alert threshold. Consider reducing prolonged outdoor exertion.</span>`;
      } else {
        alertBanner.classList.add('hidden');
      }
    }

    const profiles = {
      general: {
        title: 'General Public Awareness',
        badge: aqi === null ? 'Unavailable' : (isClean ? 'Favorable' : 'Check Sensitivity'),
        badgeClass: city.statusClass,
        tips: [
          { title: 'Everyday Outdoor Activity', desc: city.recommendations?.outdoor?.desc || 'Check local conditions.' },
          { title: 'Commute Choices', desc: 'Walking or cycling on quieter side streets lowers exposure compared to congested arterial lanes.' },
          { title: 'Monitor Changes', desc: 'Air quality shifts across morning, afternoon, and evening traffic cycles.' }
        ]
      },
      children: {
        title: 'Children & Schools Awareness',
        badge: aqi === null ? 'Unavailable' : (isClean ? 'Play Outdoors' : 'Pace Heavy Play'),
        badgeClass: city.statusClass,
        tips: [
          { title: 'Higher Air Intake per kg', desc: 'Children breathe faster relative to body weight during active play, making outdoor timing helpful.' },
          { title: 'School Drop-Off Zones', desc: 'Minimize time standing beside idling buses or cars at pickup gates.' },
          { title: 'Flexible Recess', desc: aqi !== null && aqi > 150 ? 'Shift vigorous sports indoors when particulate levels are elevated.' : 'Standard outdoor school play is generally appropriate.' }
        ]
      },
      elderly: {
        title: 'Older Adults & Caregivers',
        badge: aqi === null ? 'Unavailable' : (isClean ? 'Comfortable' : 'Use Caution'),
        badgeClass: city.statusClass,
        tips: [
          { title: 'Walk Timing', desc: 'Mid-morning walks often have better dispersion than stagnant early-morning conditions.' },
          { title: 'Indoor Comfort', desc: city.recommendations?.ventilation?.desc || 'Keep indoor spaces comfortable and dust-free.' },
          { title: 'Symptom Awareness', desc: 'If unusual shortness of breath or fatigue occurs, pause outdoor exertion and contact a healthcare professional.' }
        ]
      },
      asthma: {
        title: 'Sensitive Airways & Asthma Awareness',
        badge: aqi === null ? 'Unavailable' : (isClean ? 'Low Ambient Trigger' : 'Extra Caution'),
        badgeClass: city.statusClass,
        tips: [
          { title: 'Follow Personal Action Plan', desc: 'Always keep prescribed relief inhalers handy according to your clinician’s instructions.' },
          { title: 'Pollutant Triggers', desc: 'Both fine particles (PM2.5) and traffic NO₂ or afternoon ozone can irritate sensitive airways.' },
          { title: 'Cleaner Routes', desc: 'Choose parks or indoor tracks when local station readings rise above Moderate.' }
        ]
      },
      athletes: {
        title: 'Outdoor Exercisers & Runners',
        badge: aqi === null ? 'Unavailable' : (isClean ? 'Ideal Training' : 'Adjust Intensity'),
        badgeClass: city.statusClass,
        tips: [
          { title: 'Ventilation Volume', desc: 'Hard running multiplies air volume inhaled per minute, increasing pollutant dose.' },
          { title: 'Session Timing', desc: 'Train early before rush-hour traffic or in green spaces buffered from roadways.' },
          { title: 'Indoor Alternatives', desc: aqi !== null && aqi > 150 ? 'Substitute intense intervals with indoor cross-training today.' : 'Adjust effort based on how you feel.' }
        ]
      }
    };

    const p = profiles[groupKey] || profiles.general;
    container.innerHTML = `
      <div class="card-header">
        <div><h2 class="card-title">${p.title}</h2><span class="card-sub">Contextualized for ${city.name} • ${city.standard.toUpperCase()} AQI: ${aqi ?? 'Unavailable'} (${city.status})</span></div>
        <span class="aqi-badge ${p.badgeClass}">${p.badge}</span>
      </div>
      <div class="health-grid-items">
        ${p.tips.map(t => `<div class="hg-item"><h3 class="hg-item-title"><i data-lucide="check-circle"></i> ${t.title}</h3><p class="hg-item-desc">${t.desc}</p></div>`).join('')}
      </div>
    `;
    if (window.lucide) window.lucide.createIcons();
  },

  renderIndoorContext() {
    const card = document.getElementById('indoorContextCard');
    if (!card) return;
    const c = this.activeCityData || window.AeroDataService.buildLocalCityTelemetry(this.currentCityId, this.settings.aqiStandard);
    const aqi = c.aqi;
    let guidance = 'Outdoor telemetry is currently unavailable; inspect local conditions before opening windows widely.';
    if (aqi !== null) {
      guidance = aqi <= 50
        ? `Outdoor air in ${c.name} is Good (AQI ${aqi}). Natural cross-ventilation by opening windows is beneficial for clearing indoor CO₂ and cooking emissions.`
        : (aqi <= 100
          ? `Outdoor air in ${c.name} is Moderate (AQI ${aqi}). Brief midday ventilation away from traffic peaks is reasonable; keep kitchen exhaust on while cooking.`
          : `Outdoor air in ${c.name} is elevated (AQI ${aqi} • ${c.status}). Keep windows closed during peak haze and run HEPA filtration if available while avoiding indoor smoke sources.`);
    }
    card.innerHTML = `
      <div class="card-header">
        <div>
          <h2 class="card-title">Outdoor-to-Indoor Ventilation Context (${c.name})</h2>
          <span class="card-sub">Based on ${c.data_mode.toUpperCase()} outdoor reading • ${c.lastUpdatedLabel}</span>
        </div>
        <span class="aqi-badge ${c.statusClass}">${aqi !== null ? `Outdoor AQI ${aqi}` : 'Unavailable'}</span>
      </div>
      <p style="font-size:13px; color:var(--ap-muted); line-height:1.55;">${guidance}</p>
    `;
  },

  bindComparisonSelectors() {
    ['compareCity1', 'compareCity2', 'compareCity3'].forEach(id => {
      document.getElementById(id)?.addEventListener('change', () => this.renderCityComparison());
    });
  },

  async renderCityComparison() {
    this._comparisonRequestSeq = (this._comparisonRequestSeq || 0) + 1;
    const reqSeq = this._comparisonRequestSeq;
    if (this._comparisonAbortController) {
      try { this._comparisonAbortController.abort(); } catch (_) {}
    }
    this._comparisonAbortController = new AbortController();

    const id1 = document.getElementById('compareCity1')?.value || 'pune';
    const id2 = document.getElementById('compareCity2')?.value || 'mumbai';
    const id3 = document.getElementById('compareCity3')?.value || 'none';
    const ids = [id1, id2];
    if (id3 && id3 !== 'none') ids.push(id3);

    const std = this.settings.aqiStandard;
    const cities = await Promise.all(ids.map(id => window.AeroDataService.getCityData(id, std, {
      signal: this._comparisonAbortController.signal
    })));
    if (reqSeq !== this._comparisonRequestSeq || cities.some(c => c?._aborted)) return;

    const warnBox = document.getElementById('comparisonWarningBox');
    const modes = new Set(cities.map(c => c.data_mode));
    const timestamps = new Set(cities.map(c => c.lastUpdatedLabel));
    if (warnBox) {
      if (modes.size > 1 || modes.has('unavailable')) {
        warnBox.classList.remove('hidden');
        warnBox.innerHTML = `<strong>Comparability Warning:</strong><span>Selected cities include mixed or unavailable data feeds. Interpret differences cautiously.</span>`;
      } else if (timestamps.size > 1) {
        warnBox.classList.remove('hidden');
        warnBox.innerHTML = `<strong>Timestamp Context:</strong><span>Cities are normalized under the same <strong>${std.toUpperCase()}</strong> standard, though local observation timestamps differ by timezone.</span>`;
      } else {
        warnBox.classList.add('hidden');
      }
    }

    const deck = document.getElementById('comparisonCardsDeck');
    if (deck) {
      deck.innerHTML = cities.map(c => `
        <div class="compare-city-card">
          <div class="compare-card-header">
            <div><h3 class="cc-city-name">${c.name}</h3><span class="cc-city-country">${c.country} • ${c.lastUpdatedLabel}</span></div>
            <span class="aqi-badge ${c.statusClass}">${c.status}</span>
          </div>
          <div class="cc-score-row">
            <span class="cc-aqi-val">${c.aqi ?? 'N/A'}</span>
            <span style="font-size:11px; font-weight:700; color:var(--ap-muted);">${std.toUpperCase()} AQI</span>
            <span class="data-mode-pill ${c.data_mode}" style="margin-left:auto;">${c.data_mode.toUpperCase()}</span>
          </div>
          <div class="cc-pollutants-list">
            <div class="cc-pollutant-row"><span>PM2.5</span><strong>${c.pollutants.pm25.value ?? 'N/A'} µg/m³</strong></div>
            <div class="cc-pollutant-row"><span>PM10</span><strong>${c.pollutants.pm10.value ?? 'N/A'} µg/m³</strong></div>
            <div class="cc-pollutant-row"><span>NO₂</span><strong>${c.pollutants.no2.value ?? 'N/A'} ppb</strong></div>
            <div class="cc-pollutant-row"><span>O₃</span><strong>${c.pollutants.o3.value ?? 'N/A'} ppb</strong></div>
          </div>
          <div class="form-caption">Source: ${c.data_source}</div>
        </div>
      `).join('');
    }

    const ctx = document.getElementById('comparisonChartCanvas');
    if (ctx && typeof Chart !== 'undefined') {
      if (this.charts.comparisonRadar) this.charts.comparisonRadar.destroy();
      const palette = this.theme === 'light'
        ? ['#09644f', '#a43c27', '#0369a1']
        : ['#5eead4', '#ff9177', '#7dd3fc'];
      this.charts.comparisonRadar = new Chart(ctx, {
        type: 'bar',
        data: {
          labels: ['PM2.5 (µg/m³)', 'PM10 (µg/m³)', 'NO₂ (ppb)', 'O₃ (ppb)', 'SO₂ (ppb)'],
          datasets: cities.map((c, idx) => ({
            label: `${c.name} (${std.toUpperCase()} AQI: ${c.aqi ?? 'N/A'})`,
            data: [c.pollutants.pm25.value, c.pollutants.pm10.value, c.pollutants.no2.value, c.pollutants.o3.value, c.pollutants.so2.value],
            backgroundColor: palette[idx % palette.length],
            borderRadius: 6
          }))
        },
        options: this._chartThemeOptions()
      });
    }

    const table = document.getElementById('comparisonTable');
    if (table) {
      table.innerHTML = `
        <thead><tr><th>Metric</th>${cities.map(c => `<th>${c.name}</th>`).join('')}<th>Reference Note</th></tr></thead>
        <tbody>
          <tr><td><strong>${std.toUpperCase()} AQI</strong></td>${cities.map(c => `<td><span class="aqi-badge ${c.statusClass}">${c.aqi ?? 'N/A'} (${c.status})</span></td>`).join('')}<td>Same standard applied to all cities</td></tr>
          <tr><td><strong>PM2.5</strong></td>${cities.map(c => `<td class="mono-num">${c.pollutants.pm25.value ?? 'Unavailable'} µg/m³</td>`).join('')}<td>WHO 24h target: 15 µg/m³</td></tr>
          <tr><td><strong>PM10</strong></td>${cities.map(c => `<td class="mono-num">${c.pollutants.pm10.value ?? 'Unavailable'} µg/m³</td>`).join('')}<td>WHO 24h target: 45 µg/m³</td></tr>
          <tr><td><strong>NO₂</strong></td>${cities.map(c => `<td class="mono-num">${c.pollutants.no2.value ?? 'Unavailable'} ppb</td>`).join('')}<td>Traffic combustion marker</td></tr>
          <tr><td><strong>O₃</strong></td>${cities.map(c => `<td class="mono-num">${c.pollutants.o3.value ?? 'Unavailable'} ppb</td>`).join('')}<td>Photochemical oxidant</td></tr>
          <tr><td><strong>Timestamp</strong></td>${cities.map(c => `<td class="mono-num">${c.lastUpdatedLabel}</td>`).join('')}<td>Local reporting snapshot</td></tr>
        </tbody>
      `;
    }
  },

  syncTempUnitUI() {
    const unit = this.settings.tempUnit === 'fahrenheit' ? 'fahrenheit' : 'celsius';
    const lbl = document.getElementById('topbarTempUnitLabel');
    if (lbl) lbl.textContent = unit === 'fahrenheit' ? '°F' : '°C';
    document.querySelectorAll('input[name="tempUnit"]').forEach(r => {
      r.checked = r.value === unit;
    });
  },

  bindSettingsControls() {
    const defaultCitySelect = document.getElementById('defaultCitySelect');
    const dataSourceSelect = document.getElementById('dataSourceModeSelect');
    const dataSourceCaption = document.getElementById('dataSourceModeCaption');
    const stdSelect = document.getElementById('aqiStandardSelect');
    const slider = document.getElementById('aqiAlertSlider');
    const sliderVal = document.getElementById('alertSliderVal');
    const toastToggle = document.getElementById('toastAlertsToggle');
    const sensitiveToggle = document.getElementById('sensitiveAlertsToggle');
    const suggestionsToggle = document.getElementById('showSuggestionsToggle');
    const saveChatToggle = document.getElementById('saveChatSessionToggle');
    const clearStoredChatBtn = document.getElementById('clearStoredChatBtn');
    const transparencyBtn = document.getElementById('openTransparencyFromSettingsBtn');
    const stdCaption = document.getElementById('standardLimitationCaption');

    if (defaultCitySelect && window.AERO_DEMO_CITIES) {
      defaultCitySelect.innerHTML = Object.values(window.AERO_DEMO_CITIES)
        .map(c => `<option value="${c.id}">${this.escapeHtml(c.name)}, ${this.escapeHtml(c.country)}</option>`)
        .join('');
    }

    const modeCaptions = {
      'flask-demo': 'Queries the Flask REST API using curated baseline simulation telemetry.',
      'flask-live': 'Queries live atmospheric & weather observations from Open-Meteo via Flask.',
      'demo': 'Runs offline in the browser using the built-in curated simulation dataset.'
    };

    const syncControlsFromState = () => {
      if (defaultCitySelect) defaultCitySelect.value = this.settings.defaultCity || 'new-york';
      const activeMode = this.settings.dataSourceMode || window.AeroDataService?.mode || 'flask-demo';
      if (dataSourceSelect) dataSourceSelect.value = activeMode;
      if (dataSourceCaption) dataSourceCaption.textContent = modeCaptions[activeMode] || modeCaptions['flask-demo'];
      if (stdSelect) stdSelect.value = this.settings.aqiStandard || 'epa';
      if (stdCaption) stdCaption.textContent = window.AeroAqiEngine.standardMeta(this.settings.aqiStandard).label + ' active across dashboard & comparisons.';
      if (slider) slider.value = String(this.settings.alertThreshold ?? 100);
      if (sliderVal) sliderVal.textContent = `AQI > ${this.settings.alertThreshold ?? 100}`;
      this.syncTempUnitUI();
      document.querySelectorAll('input[name="settingsTheme"]').forEach(r => {
        r.checked = r.value === this.theme;
      });
      if (toastToggle) toastToggle.checked = Boolean(this.settings.toastAlerts);
      if (sensitiveToggle) sensitiveToggle.checked = Boolean(this.settings.sensitiveAlerts);
      if (suggestionsToggle) suggestionsToggle.checked = Boolean(this.settings.showSuggestions);
      if (saveChatToggle) saveChatToggle.checked = Boolean(this.settings.saveChatSession);
    };
    syncControlsFromState();

    document.getElementById('topbarTempUnitBtn')?.addEventListener('click', () => {
      this.settings.tempUnit = this.settings.tempUnit === 'fahrenheit' ? 'celsius' : 'fahrenheit';
      this.persistSettings();
      this.syncTempUnitUI();
      if (this.activeCityData) this.renderCommandCentre(this.activeCityData);
      this.showToast(`Temperature units set to ${this.settings.tempUnit === 'fahrenheit' ? 'Fahrenheit (°F)' : 'Celsius (°C)'}.`, 'info');
    });

    defaultCitySelect?.addEventListener('change', async (e) => {
      const nextCity = e.target.value;
      this.settings.defaultCity = nextCity;
      this.persistSettings();
      const citySel = document.getElementById('quickCitySelect');
      if (citySel) citySel.value = nextCity;
      await this.loadCityData(nextCity);
      this.showToast(`Default city updated to ${window.AERO_DEMO_CITIES[nextCity]?.name || nextCity}.`, 'success');
    });

    dataSourceSelect?.addEventListener('change', async (e) => {
      const nextMode = e.target.value;
      this.settings.dataSourceMode = nextMode;
      this.persistSettings();
      window.AeroDataService?.setMode(nextMode);
      syncControlsFromState();
      await this.loadCityData(this.currentCityId);
      const label = nextMode === 'flask-live'
        ? 'Flask Backend (Live Open-Meteo)'
        : (nextMode === 'flask-demo' ? 'Flask Backend (Demo Baseline)' : 'Local Demo Mode (Offline)');
      this.showToast(`Telemetry source switched to ${label}.`, 'success');
    });

    document.querySelectorAll('input[name="settingsTheme"]').forEach(r => {
      r.addEventListener('change', (e) => {
        this.applyTheme(e.target.value, true);
        this.showToast(`Switched to ${e.target.value === 'light' ? 'Light' : 'Dark'} mode.`, 'info');
      });
    });

    stdSelect?.addEventListener('change', async (e) => {
      this.settings.aqiStandard = e.target.value;
      this.persistSettings();
      if (stdCaption) stdCaption.textContent = window.AeroAqiEngine.standardMeta(e.target.value).label + ' active across dashboard & comparisons.';
      await this.loadCityData(this.currentCityId);
      this.showToast(`Recalculated AQI using ${e.target.value.toUpperCase()} standard.`, 'success');
    });

    document.querySelectorAll('input[name="tempUnit"]').forEach(r => {
      r.addEventListener('change', async (e) => {
        this.settings.tempUnit = e.target.value;
        this.persistSettings();
        this.syncTempUnitUI();
        await this.loadCityData(this.currentCityId);
        this.showToast(`Temperature units set to ${e.target.value === 'fahrenheit' ? 'Fahrenheit (°F)' : 'Celsius (°C)'}.`, 'info');
      });
    });

    slider?.addEventListener('input', (e) => {
      const v = parseInt(e.target.value, 10);
      this.settings.alertThreshold = v;
      this.persistSettings();
      if (sliderVal) sliderVal.textContent = `AQI > ${v}`;
      if (this.activeCityData) {
        this.renderAlerts(this.activeCityData);
        this.renderHealthProfile(this.activeHealthTab);
        if (window.lucide) window.lucide.createIcons();
      }
    });

    toastToggle?.addEventListener('change', (e) => {
      this.settings.toastAlerts = e.target.checked;
      this.persistSettings();
      this.showToast(`Threshold toast alerts ${e.target.checked ? 'enabled' : 'disabled'}.`, 'info');
    });

    sensitiveToggle?.addEventListener('change', (e) => {
      this.settings.sensitiveAlerts = e.target.checked;
      this.persistSettings();
      if (this.activeCityData) {
        this.renderAlerts(this.activeCityData);
        if (window.lucide) window.lucide.createIcons();
      }
    });

    suggestionsToggle?.addEventListener('change', (e) => {
      this.settings.showSuggestions = e.target.checked;
      this.persistSettings();
      this.syncChatSuggestionsVisibility();
    });

    saveChatToggle?.addEventListener('change', (e) => {
      this.settings.saveChatSession = e.target.checked;
      this.persistSettings();
      if (e.target.checked) {
        this._saveChatSessionIfEnabled();
        this.showToast('Session conversation persistence enabled locally.', 'info');
      } else {
        try { localStorage.removeItem('aeropulse_chat_session'); } catch (_) { /* ignore */ }
        this.showToast('Session conversation persistence turned off.', 'info');
      }
    });

    clearStoredChatBtn?.addEventListener('click', () => {
      this.clearCopilotSession(true);
    });

    transparencyBtn?.addEventListener('click', () => {
      document.getElementById('infoModalBackdrop')?.classList.remove('hidden');
    });

    document.getElementById('resetPreferencesBtn')?.addEventListener('click', async () => {
      this.settings = { ...DEFAULT_SETTINGS };
      window.AeroDataService?.setMode(this.settings.dataSourceMode);
      try {
        localStorage.removeItem('aeropulse_settings');
        localStorage.removeItem('aeropulse_chat_session');
      } catch (_) { /* ignore */ }
      this.applyTheme('dark', true);
      syncControlsFromState();
      this.syncChatSuggestionsVisibility();
      const citySel = document.getElementById('quickCitySelect');
      if (citySel) citySel.value = 'new-york';
      await this.loadCityData('new-york');
      this.showToast('Preferences reset to defaults.', 'success');
    });
  },

  bindExportTools() {
    document.getElementById('exportJsonBtn')?.addEventListener('click', () => {
      const c = this.activeCityData;
      if (!c) return;
      const blob = new Blob([JSON.stringify(c, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `aeropulse_${c.id}_${c.data_mode}.json`;
      a.click();
      URL.revokeObjectURL(url);
      this.showToast(`Exported ${c.name} JSON dataset.`, 'success');
    });

    document.getElementById('exportCsvBtn')?.addEventListener('click', () => {
      const c = this.activeCityData;
      if (!c) return;
      const rows = [
        ['City', 'Country', 'DataMode', 'Standard', 'AQI', 'Category', 'PM2.5', 'PM10', 'NO2', 'SO2', 'CO', 'O3', 'Timestamp'],
        [c.name, c.country, c.data_mode, c.standard, c.aqi ?? 'Unavailable', c.status, c.pollutants.pm25.value ?? 'Unavailable', c.pollutants.pm10.value ?? 'Unavailable', c.pollutants.no2.value ?? 'Unavailable', c.pollutants.so2.value ?? 'Unavailable', c.pollutants.co.value ?? 'Unavailable', c.pollutants.o3.value ?? 'Unavailable', c.lastUpdatedLabel]
      ];
      const csv = rows.map(r => r.map(x => `"${String(x).replace(/"/g, '""')}"`).join(',')).join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `aeropulse_${c.id}_summary.csv`;
      a.click();
      URL.revokeObjectURL(url);
      this.showToast(`Exported ${c.name} CSV summary.`, 'success');
    });
  },

  showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = 'toast';
    const icon = type === 'success' ? 'check-circle' : (type === 'warning' ? 'alert-triangle' : 'info');
    toast.innerHTML = `<i data-lucide="${icon}"></i><span>${this.escapeHtml(message)}</span>`;
    container.appendChild(toast);
    if (window.lucide) window.lucide.createIcons();
    setTimeout(() => { toast.remove(); }, 3000);
  },

  escapeHtml(str) {
    return String(str).replace(/[&<>'"]/g, t => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[t]));
  }
};

document.addEventListener('DOMContentLoaded', () => AeroApp.init());
