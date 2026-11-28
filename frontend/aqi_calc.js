/**
 * AeroPulse AQI Calculation & Environmental Utility Engine (Client-side Mirror)
 * Mirrors backend/aqi_engine.py so Demo Mode calculates real standard breakpoints
 * across US EPA, India NAQI, EU CAQI, and WHO 2021 Ratio without duplicate guesswork.
 */

'use strict';

window.AeroAqiEngine = (function () {
  const MW = { o3: 48.0, no2: 46.01, so2: 64.07, co: 28.01 };

  const EPA_BP = {
    pm25: [[0, 9.0, 0, 50], [9.1, 35.4, 51, 100], [35.5, 55.4, 101, 150], [55.5, 125.4, 151, 200], [125.5, 225.4, 201, 300], [225.5, 500.4, 301, 500]],
    pm10: [[0, 54, 0, 50], [55, 154, 51, 100], [155, 254, 101, 150], [255, 354, 151, 200], [355, 424, 201, 300], [425, 604, 301, 500]],
    o3:   [[0, 54, 0, 50], [55, 70, 51, 100], [71, 85, 101, 150], [86, 105, 151, 200], [106, 200, 201, 300], [201, 404, 301, 500]],
    no2:  [[0, 53, 0, 50], [54, 100, 51, 100], [101, 360, 101, 150], [361, 649, 151, 200], [650, 1249, 201, 300], [1250, 2049, 301, 500]],
    so2:  [[0, 35, 0, 50], [36, 75, 51, 100], [76, 185, 101, 150], [186, 304, 151, 200], [305, 604, 201, 300], [605, 1004, 301, 500]],
    co:   [[0, 4.4, 0, 50], [4.5, 9.4, 51, 100], [9.5, 12.4, 101, 150], [12.5, 15.4, 151, 200], [15.5, 30.4, 201, 300], [30.5, 50.4, 301, 500]],
  };

  const NAQI_BP = {
    pm25: [[0, 30, 0, 50], [31, 60, 51, 100], [61, 90, 101, 200], [91, 120, 201, 300], [121, 250, 301, 400], [251, 500, 401, 500]],
    pm10: [[0, 50, 0, 50], [51, 100, 51, 100], [101, 250, 101, 200], [251, 350, 201, 300], [351, 430, 301, 400], [431, 600, 401, 500]],
    no2:  [[0, 40, 0, 50], [41, 80, 51, 100], [81, 180, 101, 200], [181, 280, 201, 300], [281, 400, 301, 400], [401, 800, 401, 500]],
    o3:   [[0, 50, 0, 50], [51, 100, 51, 100], [101, 168, 101, 200], [169, 208, 201, 300], [209, 748, 301, 400], [749, 1000, 401, 500]],
    so2:  [[0, 40, 0, 50], [41, 80, 51, 100], [81, 380, 101, 200], [381, 800, 201, 300], [801, 1600, 301, 400], [1601, 2400, 401, 500]],
    co:   [[0, 1.0, 0, 50], [1.1, 2.0, 51, 100], [2.1, 10.0, 101, 200], [10.1, 17.0, 201, 300], [17.1, 34.0, 301, 400], [34.1, 50.0, 401, 500]],
  };

  const CAQI_BP = {
    pm25: [[0, 15, 0, 25], [15.1, 30, 26, 50], [30.1, 55, 51, 75], [55.1, 110, 76, 100], [110.1, 300, 101, 200]],
    pm10: [[0, 25, 0, 25], [25.1, 50, 26, 50], [50.1, 90, 51, 75], [90.1, 180, 76, 100], [180.1, 450, 101, 200]],
    no2:  [[0, 50, 0, 25], [50.1, 100, 26, 50], [100.1, 200, 51, 75], [200.1, 400, 76, 100], [400.1, 800, 101, 200]],
    o3:   [[0, 60, 0, 25], [60.1, 120, 26, 50], [120.1, 180, 51, 75], [180.1, 240, 76, 100], [240.1, 480, 101, 200]],
  };

  const LABELS = { pm25: 'PM2.5', pm10: 'PM10', o3: 'O₃', no2: 'NO₂', so2: 'SO₂', co: 'CO' };

  function ppbToUgm3(val, key) {
    if (val === null || val === undefined) return null;
    return Math.round(val * (MW[key] / 24.45) * 100) / 100;
  }

  function ppmToMgm3(val) {
    if (val === null || val === undefined) return null;
    return Math.round(val * (MW.co / 24.45) * 1000) / 1000;
  }

  function interpolate(conc, bps) {
    if (conc < 0) return 0;
    for (const [cL, cH, iL, iH] of bps) {
      if (conc <= cH) {
        if (cH === cL) return iH;
        return Math.max(0, Math.round(iL + ((conc - cL) / (cH - cL)) * (iH - iL)));
      }
    }
    return bps[bps.length - 1][3];
  }

  function classify(aqi, standard) {
    if (aqi === null || aqi === undefined) {
      return { category: 'Unavailable', statusClass: 'status-unavailable', color: '#71717A', healthInterpretation: 'Insufficient recent measurements to calculate AQI.' };
    }
    if (standard === 'in') {
      if (aqi <= 50) return { category: 'Good', statusClass: 'status-good', color: '#16A34A', healthInterpretation: 'Minimal impact on general health.' };
      if (aqi <= 100) return { category: 'Satisfactory', statusClass: 'status-good', color: '#22C55E', healthInterpretation: 'Minor breathing discomfort to sensitive people.' };
      if (aqi <= 200) return { category: 'Moderate', statusClass: 'status-moderate', color: '#D97706', healthInterpretation: 'Breathing discomfort to people with lung, asthma, and heart conditions.' };
      if (aqi <= 300) return { category: 'Poor', statusClass: 'status-sensitive', color: '#EA580C', healthInterpretation: 'Breathing discomfort to most people on prolonged exposure.' };
      if (aqi <= 400) return { category: 'Very Poor', statusClass: 'status-unhealthy', color: '#DC2626', healthInterpretation: 'Respiratory illness on prolonged exposure.' };
      return { category: 'Severe', statusClass: 'status-hazardous', color: '#7F1D1D', healthInterpretation: 'Affects healthy people and seriously impacts those with existing conditions.' };
    }
    if (standard === 'eu') {
      if (aqi <= 25) return { category: 'Very Low', statusClass: 'status-good', color: '#16A34A', healthInterpretation: 'Very clean ambient air.' };
      if (aqi <= 50) return { category: 'Low', statusClass: 'status-good', color: '#22C55E', healthInterpretation: 'Low pollution burden.' };
      if (aqi <= 75) return { category: 'Medium', statusClass: 'status-moderate', color: '#D97706', healthInterpretation: 'Moderate urban pollution.' };
      if (aqi <= 100) return { category: 'High', statusClass: 'status-sensitive', color: '#EA580C', healthInterpretation: 'Elevated pollution; sensitive groups monitor symptoms.' };
      return { category: 'Very High', statusClass: 'status-unhealthy', color: '#DC2626', healthInterpretation: 'High pollution alert; limit strenuous outdoor exertion.' };
    }
    if (standard === 'who') {
      if (aqi <= 50) return { category: 'Within WHO 24h', statusClass: 'status-good', color: '#16A34A', healthInterpretation: 'Meets WHO 2021 24-hour guideline targets.' };
      if (aqi <= 100) return { category: 'Near WHO Target', statusClass: 'status-moderate', color: '#D97706', healthInterpretation: 'Approaching or slightly exceeding WHO 2021 24h guideline.' };
      if (aqi <= 150) return { category: 'Above WHO Target', statusClass: 'status-sensitive', color: '#EA580C', healthInterpretation: 'Above WHO 2021 24-hour guideline limits.' };
      return { category: 'High WHO Exceedance', statusClass: 'status-unhealthy', color: '#DC2626', healthInterpretation: 'Substantially above WHO 2021 24-hour reference thresholds.' };
    }
    if (aqi <= 50) return { category: 'Good', statusClass: 'status-good', color: '#16A34A', healthInterpretation: 'Air quality is satisfactory and poses little or no risk.' };
    if (aqi <= 100) return { category: 'Moderate', statusClass: 'status-moderate', color: '#D97706', healthInterpretation: 'Acceptable; unusually sensitive people may experience mild effects.' };
    if (aqi <= 150) return { category: 'Unhealthy for Sensitive Groups', statusClass: 'status-sensitive', color: '#EA580C', healthInterpretation: 'Sensitive groups may experience health effects.' };
    if (aqi <= 200) return { category: 'Unhealthy', statusClass: 'status-unhealthy', color: '#DC2626', healthInterpretation: 'Everyone may begin to experience health effects.' };
    if (aqi <= 300) return { category: 'Very Unhealthy', statusClass: 'status-very-unhealthy', color: '#9333EA', healthInterpretation: 'Health alert: increased risk for everyone.' };
    return { category: 'Hazardous', statusClass: 'status-hazardous', color: '#7F1D1D', healthInterpretation: 'Emergency conditions: entire population likely affected.' };
  }

  function compute(values, standard = 'epa') {
    const std = (standard || 'epa').toLowerCase();
    const subIndices = {};
    let limitation = '';

    if (std === 'in') {
      const conv = {
        pm25: values.pm25,
        pm10: values.pm10,
        o3: ppbToUgm3(values.o3, 'o3'),
        no2: ppbToUgm3(values.no2, 'no2'),
        so2: ppbToUgm3(values.so2, 'so2'),
        co: ppmToMgm3(values.co)
      };
      for (const [k, bps] of Object.entries(NAQI_BP)) {
        if (conv[k] !== null && conv[k] !== undefined) subIndices[k] = interpolate(conv[k], bps);
      }
      limitation = 'India CPCB NAQI normally averages 24h (8h for CO/O3); applied here to instantaneous readings for comparison.';
    } else if (std === 'eu') {
      const conv = { pm25: values.pm25, pm10: values.pm10, o3: ppbToUgm3(values.o3, 'o3'), no2: ppbToUgm3(values.no2, 'no2') };
      for (const [k, bps] of Object.entries(CAQI_BP)) {
        if (conv[k] !== null && conv[k] !== undefined) subIndices[k] = interpolate(conv[k], bps);
      }
      limitation = 'European CAQI evaluates hourly PM2.5, PM10, NO2, and O3 in µg/m³.';
    } else if (std === 'who') {
      const conv = {
        pm25: values.pm25, pm10: values.pm10,
        o3: ppbToUgm3(values.o3, 'o3'), no2: ppbToUgm3(values.no2, 'no2'),
        so2: ppbToUgm3(values.so2, 'so2'), co: ppmToMgm3(values.co)
      };
      const targets = { pm25: 15.0, pm10: 45.0, o3: 100.0, no2: 25.0, so2: 40.0, co: 4.0 };
      for (const [k, target] of Object.entries(targets)) {
        if (conv[k] !== null && conv[k] !== undefined) subIndices[k] = Math.max(0, Math.round((conv[k] / target) * 50));
      }
      limitation = 'WHO 2021 Ratio Index scales 50 = WHO 24-hour target (8h for O3). Analytical benchmark, not a statutory scale.';
    } else {
      for (const [k, bps] of Object.entries(EPA_BP)) {
        if (values[k] !== null && values[k] !== undefined) subIndices[k] = interpolate(values[k], bps);
      }
      limitation = 'US EPA AQI (2024 PM2.5 breakpoints) applied to current concentrations for a NowCast-style snapshot.';
    }

    const keys = Object.keys(subIndices);
    if (keys.length === 0) {
      return { aqi: null, standard: std, dominantPollutant: null, subIndices: {}, limitation, ...classify(null, std) };
    }
    const domKey = keys.reduce((a, b) => (subIndices[a] >= subIndices[b] ? a : b));
    const aqi = subIndices[domKey];
    return {
      aqi,
      standard: std,
      dominantPollutant: LABELS[domKey] || domKey.toUpperCase(),
      subIndices,
      limitation,
      ...classify(aqi, std)
    };
  }

  function formatCoords(coords) {
    if (!coords || coords.length < 2) return 'Unavailable';
    const lat = Number(coords[0]);
    const lon = Number(coords[1]);
    const latDir = lat >= 0 ? 'N' : 'S';
    const lonDir = lon >= 0 ? 'E' : 'W';
    return `${Math.abs(lat).toFixed(4)}° ${latDir}, ${Math.abs(lon).toFixed(4)}° ${lonDir}`;
  }

  function standardMeta(standard) {
    const map = {
      epa: { label: 'US EPA AQI (0–500)', unit: 'US AQI', maxScale: 350 },
      in:  { label: 'India CPCB NAQI (0–500)', unit: 'IN NAQI', maxScale: 400 },
      eu:  { label: 'European CAQI (0–100+)', unit: 'EU CAQI', maxScale: 150 },
      who: { label: 'WHO 2021 Guideline Ratio', unit: 'WHO Ratio', maxScale: 250 }
    };
    return map[standard] || map.epa;
  }

  return { compute, classify, formatCoords, standardMeta };
})();
