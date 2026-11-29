/**
 * AeroPulse Demo Datasets & Dual-Mode Data Connector (AeroDataService)
 * Supports:
 *  - 'demo'       : Local client-side curated simulation dataset (zero backend needed)
 *  - 'flask-demo' : Flask REST API serving curated dataset + Gemini Copilot (if configured)
 *  - 'flask-live' : Flask REST API querying live Open-Meteo Air Quality & Weather
 */

'use strict';

window.AERO_DEMO_CITIES = {
  'new-york': {
    id: 'new-york', name: 'New York', state: 'New York', country: 'United States', timezone: 'EST',
    coords: [40.7128, -74.0060],
    headline: 'Air Quality is Satisfactory',
    description: 'Coastal Atlantic breeze is maintaining effective particulate dispersion across Manhattan, Brooklyn, and Queens.',
    lastUpdated: '2026-11-26T09:30:00-05:00', lastUpdatedLabel: 'Nov 26, 2026 • 09:30 EST',
    weather: { tempC: 14.4, tempF: 57.9, humidity: 54, windSpeedKmh: 14, windSpeed: '14 km/h', windDirection: 'ENE', pressure: '1014 hPa', uvIndex: '3.2 (Moderate)', visibility: '16.2 km', condition: 'Partly Cloudy' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 9.8, prevValue: 11.1, unit: 'µg/m³', limit: 15.0, impact: 'Low alveolar deposition risk at current levels', source: 'Light vehicular exhaust, maritime breeze dispersion' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 18.2, prevValue: 19.5, unit: 'µg/m³', limit: 45.0, impact: 'Minimal upper airway irritation', source: 'Pavement abrasion, localized construction dust' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 34.5, prevValue: 31.2, unit: 'ppb', limit: 70.0, impact: 'Mild photochemical oxidation baseline', source: 'Secondary reaction of VOCs and NOx with sunlight' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 16.4, prevValue: 18.9, unit: 'ppb', limit: 53.0, impact: 'Negligible bronchial hyperreactivity', source: 'Commercial diesel vehicles and urban corridors' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 3.1, prevValue: 3.3, unit: 'ppb', limit: 75.0, impact: 'Near baseline atmospheric levels', source: 'Building heating and harbor shipping corridors' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.42, prevValue: 0.45, unit: 'ppm', limit: 9.0, impact: 'Safe oxyhemoglobin binding equilibrium', source: 'Urban traffic combustion' }
    },
    stations: [
      { id: 'NY-STA-0101', name: 'Central Park Meteorological Stn', coords: [40.7812, -73.9665], pm25: 8.4, pm10: 15.2, no2: 14.0, o3: 33.2, status: 'Online', lastUpdated: 'Nov 26 • 09:25 EST', hardware: 'AeroSensor PRO OPC-N3' },
      { id: 'NY-STA-0102', name: 'Lower Manhattan Battery Node', coords: [40.7033, -74.0170], pm25: 10.6, pm10: 19.8, no2: 19.4, o3: 35.1, status: 'Online', lastUpdated: 'Nov 26 • 09:30 EST', hardware: 'MetOne BAM-1020' },
      { id: 'NY-STA-0103', name: 'Queens Long Island City Sensor', coords: [40.7447, -73.9485], pm25: 11.2, pm10: 21.0, no2: 21.1, o3: 34.0, status: 'Online', lastUpdated: 'Nov 26 • 09:28 EST', hardware: 'Grimm EDM 180' },
      { id: 'NY-STA-0104', name: 'Brooklyn Prospect Park Station', coords: [40.6602, -73.9690], pm25: 9.0, pm10: 16.5, no2: 13.8, o3: 35.8, status: 'Online', lastUpdated: 'Nov 26 • 09:20 EST', hardware: 'Teledyne API T640' }
    ]
  },
  'pune': {
    id: 'pune', name: 'Pune', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [18.5204, 73.8567],
    headline: 'Moderate Particulate Accumulation',
    description: 'Morning valley calmness in the Mutha basin has elevated fine and coarse dust near arterial junctions, with afternoon westerly winds expected to aid dispersion.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 25.6, tempF: 78.1, humidity: 52, windSpeedKmh: 8, windSpeed: '8 km/h', windDirection: 'W', pressure: '1015 hPa', uvIndex: '6.1 (High)', visibility: '8.4 km', condition: 'Hazy Sunshine' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 44.6, prevValue: 39.2, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory irritation for sensitive groups during prolonged outdoor exposure', source: 'Two-wheeler & diesel traffic, construction dust, morning inversion' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 92.4, prevValue: 85.0, unit: 'µg/m³', limit: 45.0, impact: 'Upper airway dryness and throat irritation near busy roads', source: 'Metro corridor construction & road dust resuspension' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 41.0, prevValue: 36.5, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime photochemical oxidant buildup', source: 'Solar radiation reacting with urban traffic NOx & VOCs' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 34.2, prevValue: 31.8, unit: 'ppb', limit: 53.0, impact: 'Mild airway reactivity along high-density corridors', source: 'Peak-hour vehicular congestion (Hinjewadi / Shivajinagar)' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 8.4, prevValue: 8.0, unit: 'ppb', limit: 75.0, impact: 'Low baseline irritation', source: 'Industrial belt operations around Pimpri-Chinchwad' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 1.15, prevValue: 1.08, unit: 'ppm', limit: 9.0, impact: 'Below clinical concern thresholds', source: 'Idling traffic at signalized intersections' }
    },
    stations: [
      { id: 'PNQ-STA-01', name: 'Shivajinagar SAFAR Observatory', coords: [18.5308, 73.8475], pm25: 46.2, pm10: 96.0, no2: 36.8, o3: 40.5, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'SAFAR-IITM Reference BAM' },
      { id: 'PNQ-STA-02', name: 'Kothrud Residential Node', coords: [18.5074, 73.8077], pm25: 38.4, pm10: 79.5, no2: 29.0, o3: 42.1, status: 'Online', lastUpdated: 'Nov 26 • 10:20 IST', hardware: 'MPCB CAAQMS Analyzer' },
      { id: 'PNQ-STA-03', name: 'Lohegaon Airport Perimeter', coords: [18.5821, 73.9197], pm25: 51.0, pm10: 108.4, no2: 38.4, o3: 39.2, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'MetOne BAM-1020' },
      { id: 'PNQ-STA-04', name: 'Katraj Valley Sensor', coords: [18.4529, 73.8652], pm25: null, pm10: null, no2: null, o3: null, status: 'Offline', lastUpdated: 'Nov 25 • 22:10 IST', hardware: 'AeroSensor OPC (Maintenance)' }
    ]
  },
  'mumbai': {
    id: 'mumbai', name: 'Mumbai', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [19.0760, 72.8777],
    headline: 'Moderate Coastal Haze',
    description: 'Arabian Sea breezes are dispersing western coastal emissions, while eastern industrial and highway corridors show elevated particulate concentrations.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 29.2, tempF: 84.6, humidity: 68, windSpeedKmh: 15, windSpeed: '15 km/h', windDirection: 'WNW', pressure: '1013 hPa', uvIndex: '6.8 (High)', visibility: '6.5 km', condition: 'Coastal Haze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 58.2, prevValue: 62.5, unit: 'µg/m³', limit: 15.0, impact: 'Elevated risk of respiratory discomfort for sensitive individuals', source: 'Urban construction, port shipping, arterial highway diesel exhaust' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 118.5, prevValue: 124.0, unit: 'µg/m³', limit: 45.0, impact: 'Noticeable dust irritation outdoors near construction corridors', source: 'Coastal road works, metro infrastructure dust, sea-salt aerosols' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 38.4, prevValue: 35.0, unit: 'ppb', limit: 70.0, impact: 'Moderate photochemical oxidant level', source: 'Daytime UV reaction with transport emissions' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 41.6, prevValue: 44.1, unit: 'ppb', limit: 53.0, impact: 'Can trigger mild airway tightening in sensitive asthmatics', source: 'Western & Eastern Express Highway traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 11.2, prevValue: 11.8, unit: 'ppb', limit: 75.0, impact: 'Low-to-moderate coastal industrial trace', source: 'Marine shipping fuel and Chembur industrial corridor' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 1.48, prevValue: 1.60, unit: 'ppm', limit: 9.0, impact: 'Low systemic burden in open areas', source: 'Dense urban traffic congestion' }
    },
    stations: [
      { id: 'BOM-STA-01', name: 'Colaba Coastal Observatory', coords: [18.9067, 72.8147], pm25: 42.1, pm10: 88.0, no2: 30.2, o3: 40.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'SAFAR-IITM Reference Array' },
      { id: 'BOM-STA-02', name: 'Bandra-Kurla Complex CAAQMS', coords: [19.0653, 72.8682], pm25: 64.8, pm10: 132.4, no2: 46.5, o3: 37.8, status: 'Online', lastUpdated: 'Nov 26 • 10:30 IST', hardware: 'MPCB Continuous Analyzer' },
      { id: 'BOM-STA-03', name: 'Chembur Industrial Perimeter', coords: [19.0522, 72.9005], pm25: 71.4, pm10: 144.0, no2: 49.0, o3: 36.2, status: 'Online', lastUpdated: 'Nov 26 • 10:22 IST', hardware: 'Thermo 5014i' }
    ]
  },
  'bengaluru': {
    id: 'bengaluru', name: 'Bengaluru', state: 'Karnataka', country: 'India', timezone: 'IST',
    coords: [12.9716, 77.5946],
    headline: 'Moderate Plateau Air Quality',
    description: 'Elevated Deccan plateau breeze keeps background particulates moderate, though Outer Ring Road and Silk Board traffic nodes show localized NO₂ increases.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 23.8, tempF: 74.8, humidity: 61, windSpeedKmh: 16, windSpeed: '16 km/h', windDirection: 'ENE', pressure: '1015 hPa', uvIndex: '5.4 (Moderate)', visibility: '12.0 km', condition: 'Breezy & Clear' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 24.5, prevValue: 27.1, unit: 'µg/m³', limit: 15.0, impact: 'Moderate exposure; exceeds WHO 24h target but within lower urban range', source: 'Urban commuter traffic and localized road dust' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 54.0, prevValue: 58.6, unit: 'µg/m³', limit: 45.0, impact: 'Mild upper airway irritation along major junctions', source: 'Metro rail construction and vehicular resuspension' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 33.0, prevValue: 30.2, unit: 'ppb', limit: 70.0, impact: 'Acceptable daytime photochemical level', source: 'Solar conversion of urban exhaust precursors' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 27.4, prevValue: 29.0, unit: 'ppb', limit: 53.0, impact: 'Localized roadside elevation', source: 'Silk Board and Outer Ring Road congestion' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 5.2, prevValue: 5.4, unit: 'ppb', limit: 75.0, impact: 'Minimal respiratory burden', source: 'Backup diesel generators and regional fuel use' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.78, prevValue: 0.84, unit: 'ppm', limit: 9.0, impact: 'Safe ambient concentration', source: 'Two-wheeler and cab idling' }
    },
    stations: [
      { id: 'BLR-STA-01', name: 'Hebbal Veterinary Campus', coords: [13.0358, 77.5970], pm25: 22.8, pm10: 49.5, no2: 25.0, o3: 34.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'KSPCB CAAQMS Array' },
      { id: 'BLR-STA-02', name: 'Silk Board Junction Monitor', coords: [12.9177, 77.6238], pm25: 31.4, pm10: 68.2, no2: 35.8, o3: 31.5, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'MetOne BAM-1020' },
      { id: 'BLR-STA-03', name: 'Cubbon Park Botanical Node', coords: [12.9764, 77.5929], pm25: 18.2, pm10: 40.1, no2: 19.8, o3: 34.4, status: 'Online', lastUpdated: 'Nov 26 • 10:15 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'delhi': {
    id: 'delhi', name: 'Delhi', state: 'NCT of Delhi', country: 'India', timezone: 'IST',
    coords: [28.6139, 77.2090],
    headline: 'Critical Particulate Accumulation',
    description: 'Low wind speeds and winter nocturnal thermal inversion are trapping fine particulate matter across the Indo-Gangetic basin.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 18.0, tempF: 64.4, humidity: 82, windSpeedKmh: 4, windSpeed: '4 km/h', windDirection: 'NW', pressure: '1016 hPa', uvIndex: '1.8 (Low)', visibility: '1.2 km', condition: 'Dense Haze / Inversion' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 168.4, prevValue: 154.0, unit: 'µg/m³', limit: 15.0, impact: 'Severe respiratory & cardiovascular strain; avoid outdoor exertion', source: 'Regional biomass smoke, winter inversion, diesel transport & kilns' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 294.0, prevValue: 276.5, unit: 'µg/m³', limit: 45.0, impact: 'Pronounced airway irritation and reduced visibility', source: 'Road dust resuspension, construction & regional dry soil transport' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 42.0, prevValue: 39.4, unit: 'ppb', limit: 70.0, impact: 'Moderate photochemical oxidant contribution', source: 'NOx and VOC transformations under filtered sunlight' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 68.2, prevValue: 64.5, unit: 'ppb', limit: 53.0, impact: 'Heightened bronchial hyperreactivity in sensitive groups', source: 'Heavy transport corridor congestion & industrial boilers' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 18.4, prevValue: 17.2, unit: 'ppb', limit: 75.0, impact: 'Mild upper airway irritation', source: 'Thermal power plants and industrial combustion' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 3.8, prevValue: 3.5, unit: 'ppm', limit: 9.0, impact: 'Elevated urban combustion indicator', source: 'Solid waste burning and congested vehicle exhaust' }
    },
    stations: [
      { id: 'DEL-STA-01', name: 'Anand Vihar Comprehensive Array', coords: [28.6476, 77.3158], pm25: 210.5, pm10: 380.0, no2: 78.4, o3: 38.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MetOne BAM-1020' },
      { id: 'DEL-STA-02', name: 'RK Puram Residential Station', coords: [28.5660, 77.1767], pm25: 158.0, pm10: 275.4, no2: 64.2, o3: 43.0, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'Thermo 5014i' },
      { id: 'DEL-STA-03', name: 'Pusa Agricultural Meteorological Stn', coords: [28.6360, 77.1580], pm25: 145.2, pm10: 240.8, no2: 56.0, o3: 45.2, status: 'Online', lastUpdated: 'Nov 26 • 10:18 IST', hardware: 'Grimm EDM 180' },
      { id: 'DEL-STA-04', name: 'Bawana Industrial Perimeter', coords: [28.7762, 77.0511], pm25: 182.0, pm10: 318.0, no2: 71.0, o3: 39.5, status: 'Stale', lastUpdated: 'Nov 26 • 04:15 IST', hardware: 'DPCC Reference Analyzer' }
    ]
  },
  'tokyo': {
    id: 'tokyo', name: 'Tokyo', state: 'Kanto', country: 'Japan', timezone: 'JST',
    coords: [35.6762, 139.6503],
    headline: 'Air Quality is Exceptionally Clean',
    description: 'High atmospheric cleanliness with trace combustion indicators supported by steady bay winds and electrified transit.',
    lastUpdated: '2026-11-26T14:00:00+09:00', lastUpdatedLabel: 'Nov 26, 2026 • 14:00 JST',
    weather: { tempC: 16.2, tempF: 61.2, humidity: 48, windSpeedKmh: 18, windSpeed: '18 km/h', windDirection: 'NNE', pressure: '1020 hPa', uvIndex: '3.4 (Moderate)', visibility: '24.0 km', condition: 'Clear & Crisp' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 6.4, prevValue: 7.0, unit: 'µg/m³', limit: 15.0, impact: 'Negligible respiratory risk', source: 'Trace urban transit' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 12.1, prevValue: 13.0, unit: 'µg/m³', limit: 45.0, impact: 'Clear respiratory tract', source: 'Natural soil dispersion' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 24.0, prevValue: 22.8, unit: 'ppb', limit: 70.0, impact: 'Baseline tropospheric level', source: 'Minor atmospheric chemistry' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 11.8, prevValue: 12.4, unit: 'ppb', limit: 53.0, impact: 'Sub-clinical level', source: 'Electrified rail & clean fleet transit' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 1.8, prevValue: 1.9, unit: 'ppb', limit: 75.0, impact: 'Negligible sulfur footprint', source: 'Ultra-low sulfur standards' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.28, prevValue: 0.30, unit: 'ppm', limit: 9.0, impact: 'Clean ambient profile', source: 'Low-emission vehicle fleet' }
    },
    stations: [
      { id: 'TYO-STA-01', name: 'Shinjuku Gyoen National Garden', coords: [35.6852, 139.7100], pm25: 5.8, pm10: 10.9, no2: 10.2, o3: 24.5, status: 'Online', lastUpdated: 'Nov 26 • 13:55 JST', hardware: 'Shimadzu Ambient APMA' },
      { id: 'TYO-STA-02', name: 'Chiyoda Imperial Palace Observatory', coords: [35.6851, 139.7528], pm25: 5.4, pm10: 10.2, no2: 9.8, o3: 25.0, status: 'Online', lastUpdated: 'Nov 26 • 13:50 JST', hardware: 'Horiba AP-370' },
      { id: 'TYO-STA-03', name: 'Shibuya Urban Micro-Sensor', coords: [35.6580, 139.7016], pm25: 7.9, pm10: 14.5, no2: 15.4, o3: 22.8, status: 'Online', lastUpdated: 'Nov 26 • 13:58 JST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'london': {
    id: 'london', name: 'London', state: 'Greater London', country: 'United Kingdom', timezone: 'GMT',
    coords: [51.5074, -0.1278],
    headline: 'Clean Overall with Roadside NO₂ Watch',
    description: 'Steady Atlantic winds keep basin particulates low, with minor localized nitrogen dioxide increases along central traffic corridors.',
    lastUpdated: '2026-11-26T05:15:00Z', lastUpdatedLabel: 'Nov 26, 2026 • 05:15 GMT',
    weather: { tempC: 11.8, tempF: 53.2, humidity: 76, windSpeedKmh: 22, windSpeed: '22 km/h', windDirection: 'WSW', pressure: '1008 hPa', uvIndex: '0.5 (Low)', visibility: '12.0 km', condition: 'Overcast & Breezy' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 11.2, prevValue: 12.0, unit: 'µg/m³', limit: 15.0, impact: 'Low systemic penetration', source: 'Domestic heating and urban road runoff' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 20.4, prevValue: 21.8, unit: 'µg/m³', limit: 45.0, impact: 'Mild mechanical dust', source: 'Brake wear and construction' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 28.5, prevValue: 27.1, unit: 'ppb', limit: 70.0, impact: 'Suppressed by cloud cover', source: 'Regional background transport' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 24.8, prevValue: 26.4, unit: 'ppb', limit: 53.0, impact: 'Minor airway irritability near busy roads', source: 'Diesel delivery fleets and buses' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 4.2, prevValue: 4.5, unit: 'ppb', limit: 75.0, impact: 'Negligible level', source: 'Channel maritime fuel combustion' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.51, prevValue: 0.54, unit: 'ppm', limit: 9.0, impact: 'Sub-clinical baseline', source: 'Urban traffic engines' }
    },
    stations: [
      { id: 'LDN-STA-01', name: 'Hyde Park Botanical Station', coords: [51.5073, -0.1657], pm25: 9.4, pm10: 17.0, no2: 18.6, o3: 30.1, status: 'Online', lastUpdated: 'Nov 26 • 05:10 GMT', hardware: 'Thermo 5014i' },
      { id: 'LDN-STA-02', name: 'Westminster ULEZ Monitor', coords: [51.4995, -0.1357], pm25: 13.5, pm10: 24.2, no2: 32.4, o3: 26.5, status: 'Online', lastUpdated: 'Nov 26 • 05:15 GMT', hardware: 'AeroSensor PRO OPC' },
      { id: 'LDN-STA-03', name: 'Greenwich Observatory Array', coords: [51.4769, 0.0005], pm25: 10.2, pm10: 18.5, no2: 21.0, o3: 29.0, status: 'Online', lastUpdated: 'Nov 26 • 05:12 GMT', hardware: 'MetOne BAM-1020' }
    ]
  },
  'paris': {
    id: 'paris', name: 'Paris', state: 'Île-de-France', country: 'France', timezone: 'CET',
    coords: [48.8566, 2.3522],
    headline: 'Moderate Anticyclonic Accumulation',
    description: 'Gentle winds under high atmospheric pressure allow modest morning particulate retention near the Périphérique ring.',
    lastUpdated: '2026-11-26T06:15:00+01:00', lastUpdatedLabel: 'Nov 26, 2026 • 06:15 CET',
    weather: { tempC: 10.5, tempF: 50.9, humidity: 71, windSpeedKmh: 9, windSpeed: '9 km/h', windDirection: 'SE', pressure: '1018 hPa', uvIndex: '0.6 (Low)', visibility: '13.0 km', condition: 'Cool & Calm' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 14.8, prevValue: 13.5, unit: 'µg/m³', limit: 15.0, impact: 'Mild sensitivity for vulnerable respiratory groups', source: 'Residential heating and Seine basin traffic' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 24.2, prevValue: 22.9, unit: 'µg/m³', limit: 45.0, impact: 'Minor mucosal irritation', source: 'Road abrasion and urban construction' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 31.0, prevValue: 29.5, unit: 'ppb', limit: 70.0, impact: 'Moderate background oxidant level', source: 'Regional tropospheric transport' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 28.5, prevValue: 26.8, unit: 'ppb', limit: 53.0, impact: 'Mild oxidative stress near ring roads', source: 'Périphérique highway belt congestion' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 3.4, prevValue: 3.5, unit: 'ppb', limit: 75.0, impact: 'Negligible concentration', source: 'Low-sulfur heating standards' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.48, prevValue: 0.46, unit: 'ppm', limit: 9.0, impact: 'Safe oxyhemoglobin binding', source: 'Urban internal combustion engines' }
    },
    stations: [
      { id: 'PAR-STA-01', name: 'Jardin du Luxembourg Node', coords: [48.8462, 2.3371], pm25: 12.8, pm10: 21.0, no2: 24.2, o3: 32.0, status: 'Online', lastUpdated: 'Nov 26 • 06:10 CET', hardware: 'Airparif Reference BAM' },
      { id: 'PAR-STA-02', name: 'Boulevard Haussmann Traffic Stn', coords: [48.8738, 2.3297], pm25: 17.5, pm10: 28.4, no2: 34.8, o3: 29.4, status: 'Online', lastUpdated: 'Nov 26 • 06:15 CET', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'san-francisco': {
    id: 'san-francisco', name: 'San Francisco', state: 'California', country: 'United States', timezone: 'PST',
    coords: [37.7749, -122.4194],
    headline: 'Crisp Pacific Maritime Flow',
    description: 'Vigorous marine layer and onshore trade winds maintain effective dispersion across the Peninsula.',
    lastUpdated: '2026-11-25T21:15:00-08:00', lastUpdatedLabel: 'Nov 25, 2026 • 21:15 PST',
    weather: { tempC: 13.8, tempF: 56.8, humidity: 78, windSpeedKmh: 21, windSpeed: '21 km/h', windDirection: 'WNW', pressure: '1015 hPa', uvIndex: '0.0 (Night)', visibility: '18.0 km', condition: 'Cool Marine Breeze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 7.8, prevValue: 8.4, unit: 'µg/m³', limit: 15.0, impact: 'Safe baseline', source: 'Marine salt aerosols and light transit' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 14.2, prevValue: 15.0, unit: 'µg/m³', limit: 45.0, impact: 'Clean mucosal membranes', source: 'Coastal wave spray resuspension' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 26.0, prevValue: 25.2, unit: 'ppb', limit: 70.0, impact: 'Sub-threshold', source: 'Pacific background air mass' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 14.1, prevValue: 15.3, unit: 'ppb', limit: 53.0, impact: 'Low bronchial irritation', source: 'Highway 101 commute volume' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 2.2, prevValue: 2.3, unit: 'ppb', limit: 75.0, impact: 'Trace levels', source: 'Strict California CARB fuel specs' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.35, prevValue: 0.37, unit: 'ppm', limit: 9.0, impact: 'Clean baseline', source: 'Catalytic vehicle exhaust' }
    },
    stations: [
      { id: 'SF-STA-01', name: 'Presidio National Park Station', coords: [37.7989, -122.4662], pm25: 6.2, pm10: 11.5, no2: 10.5, o3: 26.8, status: 'Online', lastUpdated: 'Nov 25 • 21:10 PST', hardware: 'BAAQMD Standard FEM' },
      { id: 'SF-STA-02', name: 'Mission District Urban Monitor', coords: [37.7599, -122.4148], pm25: 8.8, pm10: 16.0, no2: 16.9, o3: 25.1, status: 'Online', lastUpdated: 'Nov 25 • 21:15 PST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'zurich': {
    id: 'zurich', name: 'Zurich', state: 'Zurich Canton', country: 'Switzerland', timezone: 'CET',
    coords: [47.3769, 8.5417],
    headline: 'Pristine Alpine Air Quality',
    description: 'Alpine air circulation combined with electrified public transit keeps particulate and gaseous emissions remarkably low.',
    lastUpdated: '2026-11-26T06:15:00+01:00', lastUpdatedLabel: 'Nov 26, 2026 • 06:15 CET',
    weather: { tempC: 7.5, tempF: 45.5, humidity: 62, windSpeedKmh: 12, windSpeed: '12 km/h', windDirection: 'S', pressure: '1022 hPa', uvIndex: '0.8 (Low)', visibility: '32.0 km', condition: 'Crisp Alpine Clear' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 4.2, prevValue: 4.5, unit: 'µg/m³', limit: 15.0, impact: 'Near zero health burden', source: 'Trace regional background' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 8.6, prevValue: 9.1, unit: 'µg/m³', limit: 45.0, impact: 'Pristine respiratory baseline', source: 'Alpine soil dust' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 21.0, prevValue: 20.5, unit: 'ppb', limit: 70.0, impact: 'Natural background tropospheric level', source: 'Biogenic alpine precursors' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 8.4, prevValue: 8.9, unit: 'ppb', limit: 53.0, impact: 'Minimal vascular stress', source: 'Light rail and electrified transit' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 1.2, prevValue: 1.3, unit: 'ppb', limit: 75.0, impact: 'Sub-detectable trace', source: 'Hydroelectric powered grid' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.18, prevValue: 0.19, unit: 'ppm', limit: 9.0, impact: 'Pristine clean baseline', source: 'Minimal combustion footprint' }
    },
    stations: [
      { id: 'ZUR-STA-01', name: 'Zurichberg Forest Sanctuary', coords: [47.3850, 8.5720], pm25: 3.5, pm10: 7.2, no2: 6.8, o3: 21.5, status: 'Online', lastUpdated: 'Nov 26 • 06:10 CET', hardware: 'Digitel DHA-80' },
      { id: 'ZUR-STA-02', name: 'Limmat River Promenade Node', coords: [47.3717, 8.5434], pm25: 4.8, pm10: 9.8, no2: 10.2, o3: 20.5, status: 'Online', lastUpdated: 'Nov 26 • 06:15 CET', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'singapore': {
    id: 'singapore', name: 'Singapore', state: 'Central Region', country: 'Singapore', timezone: 'SGT',
    coords: [1.3521, 103.8198],
    headline: 'Clean Tropical Island Flow',
    description: 'Equatorial maritime winds maintain effective air flushing across the island with low particulate buildup.',
    lastUpdated: '2026-11-26T13:00:00+08:00', lastUpdatedLabel: 'Nov 26, 2026 • 13:00 SGT',
    weather: { tempC: 30.2, tempF: 86.4, humidity: 76, windSpeedKmh: 12, windSpeed: '12 km/h', windDirection: 'NE', pressure: '1010 hPa', uvIndex: '7.2 (High)', visibility: '15.0 km', condition: 'Warm & Humid' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 10.5, prevValue: 11.2, unit: 'µg/m³', limit: 15.0, impact: 'Low systemic burden', source: 'Harbor bunkering & coastal humidity aggregation' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 18.0, prevValue: 19.1, unit: 'µg/m³', limit: 45.0, impact: 'Clean bronchial pathways', source: 'Commercial port logistics' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 22.0, prevValue: 20.4, unit: 'ppb', limit: 70.0, impact: 'Tropical background level', source: 'Solar reaction with marine air' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 18.2, prevValue: 19.0, unit: 'ppb', limit: 53.0, impact: 'Minimal risk', source: 'Shipping channels and expressways' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 5.6, prevValue: 5.8, unit: 'ppb', limit: 75.0, impact: 'Safe compliance', source: 'Petrochemical refinery scrubbers' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.38, prevValue: 0.40, unit: 'ppm', limit: 9.0, impact: 'Clean baseline', source: 'Regulated vehicle fleet' }
    },
    stations: [
      { id: 'SGP-STA-01', name: 'Gardens by the Bay Observatory', coords: [1.2816, 103.8636], pm25: 9.8, pm10: 17.2, no2: 16.4, o3: 22.8, status: 'Online', lastUpdated: 'Nov 26 • 12:55 SGT', hardware: 'NEA Ambient Monitor' },
      { id: 'SGP-STA-02', name: 'Jurong Industrial Perimeter', coords: [1.3329, 103.7436], pm25: 11.4, pm10: 19.5, no2: 20.5, o3: 21.1, status: 'Online', lastUpdated: 'Nov 26 • 12:58 SGT', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'sydney': {
    id: 'sydney', name: 'Sydney', state: 'New South Wales', country: 'Australia', timezone: 'AEDT',
    coords: [-33.8688, 151.2093],
    headline: 'Superb Coastal Air Basin',
    description: 'Southern ocean sea-breezes deliver clean, transparent atmospheric conditions across Sydney Harbour.',
    lastUpdated: '2026-11-26T16:00:00+11:00', lastUpdatedLabel: 'Nov 26, 2026 • 16:00 AEDT',
    weather: { tempC: 22.0, tempF: 71.6, humidity: 58, windSpeedKmh: 24, windSpeed: '24 km/h', windDirection: 'ENE', pressure: '1017 hPa', uvIndex: '4.2 (Moderate)', visibility: '30.0 km', condition: 'Sunny Sea Breeze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 5.2, prevValue: 5.6, unit: 'µg/m³', limit: 15.0, impact: 'Clean pulmonary baseline', source: 'Sea salt spray & minimal combustion' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 11.0, prevValue: 11.8, unit: 'µg/m³', limit: 45.0, impact: 'Clean airways', source: 'Harbour sand and coastal aerosol' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 20.4, prevValue: 19.8, unit: 'ppb', limit: 70.0, impact: 'Baseline level', source: 'Natural oceanic troposphere' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 9.8, prevValue: 10.4, unit: 'ppb', limit: 53.0, impact: 'Safe baseline', source: 'Ferry routes and CBD traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 1.5, prevValue: 1.6, unit: 'ppb', limit: 75.0, impact: 'Trace levels', source: 'Low sulfur fuel regulations' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.22, prevValue: 0.24, unit: 'ppm', limit: 9.0, impact: 'Pure ambient air', source: 'Modern vehicle emissions controls' }
    },
    stations: [
      { id: 'SYD-STA-01', name: 'Sydney Harbour Botanical Station', coords: [-33.8642, 151.2166], pm25: 4.8, pm10: 10.2, no2: 8.9, o3: 20.8, status: 'Online', lastUpdated: 'Nov 26 • 15:55 AEDT', hardware: 'NSW EPA Reference Array' },
      { id: 'SYD-STA-02', name: 'Bondi Beach Coastal Sensor', coords: [-33.8915, 151.2767], pm25: 5.5, pm10: 11.8, no2: 10.6, o3: 20.0, status: 'Online', lastUpdated: 'Nov 26 • 15:58 AEDT', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'nashik': {
    id: 'nashik', name: 'Nashik', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [19.9975, 73.7898],
    headline: 'Moderate Godavari Valley Air Quality',
    description: 'Godavari basin morning calmness modestly concentrates particulate matter near Satpur and CIDCO corridors before afternoon Sahyadri breezes improve dispersion.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 25.0, tempF: 77.0, humidity: 50, windSpeedKmh: 10, windSpeed: '10 km/h', windDirection: 'W', pressure: '1015 hPa', uvIndex: '6.0 (High)', visibility: '9.5 km', condition: 'Clear & Mildly Hazy' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 36.4, prevValue: 34.0, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory irritation for sensitive groups', source: 'Satpur-Ambad industrial estates & highway commuter dust' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 78.2, prevValue: 74.5, unit: 'µg/m³', limit: 45.0, impact: 'Mild upper airway dryness near major junctions', source: 'NH-60 corridor dust and urban construction' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 38.0, prevValue: 35.4, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime photochemical baseline', source: 'Solar conversion of regional NOx and VOCs' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 24.6, prevValue: 23.1, unit: 'ppb', limit: 53.0, impact: 'Low-to-moderate roadside irritation', source: 'Intercity freight and urban commuter traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 7.2, prevValue: 6.9, unit: 'ppb', limit: 75.0, impact: 'Low ambient concentration', source: 'MIDC industrial boilers and diesel fleets' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.92, prevValue: 0.88, unit: 'ppm', limit: 9.0, impact: 'Within safe ambient limits', source: 'Urban signalized traffic' }
    },
    stations: [
      { id: 'NSK-STA-01', name: 'Gangapur Road MPCB Observatory', coords: [20.0085, 73.7652], pm25: 32.8, pm10: 70.4, no2: 22.0, o3: 39.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB CAAQMS Analyzer' },
      { id: 'NSK-STA-02', name: 'Satpur MIDC Industrial Node', coords: [19.9912, 73.7294], pm25: 41.2, pm10: 86.5, no2: 28.4, o3: 36.8, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'MetOne BAM-1020' }
    ]
  },
  'palghar': {
    id: 'palghar', name: 'Palghar', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [19.6967, 72.7699],
    headline: 'Moderate Konkan Coastal Air Quality',
    description: 'Arabian Sea onshore breezes keep coastal Palghar relatively ventilated, with localized particulate buildup along the Tarapur-Boisar industrial and NH-48 corridor.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 28.4, tempF: 83.1, humidity: 66, windSpeedKmh: 14, windSpeed: '14 km/h', windDirection: 'WNW', pressure: '1013 hPa', uvIndex: '6.5 (High)', visibility: '8.8 km', condition: 'Coastal Breeze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 38.0, prevValue: 40.2, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory sensitivity near industrial corridors', source: 'Tarapur-Boisar industrial belt & coastal highway freight' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 82.0, prevValue: 85.4, unit: 'µg/m³', limit: 45.0, impact: 'Mild upper airway irritation along unpaved corridors', source: 'Construction activity, quarry dust, and sea-salt aerosols' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 35.2, prevValue: 33.0, unit: 'ppb', limit: 70.0, impact: 'Moderate coastal photochemical baseline', source: 'Daytime UV reaction with regional emissions' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 26.8, prevValue: 27.9, unit: 'ppb', limit: 53.0, impact: 'Mild roadside airway stress', source: 'NH-48 freight and rail corridor transit' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 9.6, prevValue: 10.1, unit: 'ppb', limit: 75.0, impact: 'Low industrial trace', source: 'Tarapur chemical & manufacturing units' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.96, prevValue: 1.02, unit: 'ppm', limit: 9.0, impact: 'Below clinical concern thresholds', source: 'Regional highway vehicles' }
    },
    stations: [
      { id: 'PAL-STA-01', name: 'Palghar Town Civil Station', coords: [19.6969, 72.7654], pm25: 34.2, pm10: 74.8, no2: 23.5, o3: 36.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB Coastal Monitor' },
      { id: 'PAL-STA-02', name: 'Boisar-Tarapur MIDC Node', coords: [19.8032, 72.7568], pm25: 43.6, pm10: 91.0, no2: 31.2, o3: 34.1, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'Thermo 5014i' }
    ]
  },
  'thane': {
    id: 'thane', name: 'Thane', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [19.2183, 72.9781],
    headline: 'Moderate Metropolitan Basin Haze',
    description: 'Eastern Express Highway traffic and Wagle-Ghodbunder construction sustain moderate particulate levels, buffered partially by Yeoor Hills and creek airflow.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 28.8, tempF: 83.8, humidity: 63, windSpeedKmh: 11, windSpeed: '11 km/h', windDirection: 'WNW', pressure: '1013 hPa', uvIndex: '6.6 (High)', visibility: '7.2 km', condition: 'Warm & Hazy' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 51.4, prevValue: 54.0, unit: 'µg/m³', limit: 15.0, impact: 'Moderate-to-sensitive respiratory load during rush hours', source: 'Ghodbunder Road & Eastern Express Highway diesel traffic' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 106.2, prevValue: 110.5, unit: 'µg/m³', limit: 45.0, impact: 'Noticeable dust near metro & flyover corridors', source: 'Urban metro civil works and road dust' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 37.8, prevValue: 35.2, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime oxidant level', source: 'Photochemical processing of MMR emissions' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 38.4, prevValue: 40.0, unit: 'ppb', limit: 53.0, impact: 'Airway irritability along highway junctions', source: 'Heavy commuter & freight corridors' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 9.8, prevValue: 10.2, unit: 'ppb', limit: 75.0, impact: 'Low industrial background', source: 'Trans-Thane Creek industrial belt' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 1.32, prevValue: 1.38, unit: 'ppm', limit: 9.0, impact: 'Low systemic burden in ventilated areas', source: 'Congested junction idling' }
    },
    stations: [
      { id: 'THN-STA-01', name: 'Upvan-Yeoor Perimeter Station', coords: [19.2256, 72.9571], pm25: 44.0, pm10: 92.0, no2: 32.1, o3: 38.5, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB CAAQMS Array' },
      { id: 'THN-STA-02', name: 'Wagle Estate Traffic Node', coords: [19.1965, 72.9510], pm25: 56.8, pm10: 116.4, no2: 42.6, o3: 36.4, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'MetOne BAM-1020' }
    ]
  },
  'nagpur': {
    id: 'nagpur', name: 'Nagpur', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [21.1458, 79.0882],
    headline: 'Moderate Central Deccan Air Quality',
    description: 'Dry Vidarbha winter air allows moderate particulate suspension across arterial corridors, with steady daytime solar mixing aiding midday dispersion.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 26.4, tempF: 79.5, humidity: 44, windSpeedKmh: 9, windSpeed: '9 km/h', windDirection: 'NE', pressure: '1016 hPa', uvIndex: '5.9 (High)', visibility: '9.0 km', condition: 'Dry & Sunny' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 46.2, prevValue: 43.5, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory irritation for sensitive groups', source: 'Urban arterial traffic, regional biomass, and dry soil dust' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 98.5, prevValue: 94.0, unit: 'µg/m³', limit: 45.0, impact: 'Upper airway dryness in dusty corridors', source: 'MIHAN / Hingna corridor road dust and construction' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 40.5, prevValue: 38.2, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime oxidant level', source: 'Clear-sky photochemical reactions' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 28.4, prevValue: 27.0, unit: 'ppb', limit: 53.0, impact: 'Mild roadside irritation', source: 'Ring Road & Wardha Road commuter traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 9.4, prevValue: 9.1, unit: 'ppb', limit: 75.0, impact: 'Low regional trace', source: 'Regional thermal generation & Hingna industrial belt' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 1.05, prevValue: 0.99, unit: 'ppm', limit: 9.0, impact: 'Within safe limits', source: 'Urban traffic & local combustion' }
    },
    stations: [
      { id: 'NGP-STA-01', name: 'Civil Lines Reference Observatory', coords: [21.1525, 79.0725], pm25: 42.0, pm10: 90.2, no2: 25.8, o3: 41.2, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB CAAQMS Analyzer' },
      { id: 'NGP-STA-02', name: 'Hingna Industrial Perimeter', coords: [21.1028, 78.9964], pm25: 51.8, pm10: 109.4, no2: 32.0, o3: 39.4, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'MetOne BAM-1020' }
    ]
  },
  'chhatrapati-sambhajinagar': {
    id: 'chhatrapati-sambhajinagar', name: 'Chhatrapati Sambhajinagar', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [19.8762, 75.3433],
    headline: 'Moderate Marathwada Basin Air Quality',
    description: 'Dry plateau conditions around Chikalthana and Waluj MIDC maintain moderate particulate dust levels with light easterly winds.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 26.0, tempF: 78.8, humidity: 46, windSpeedKmh: 10, windSpeed: '10 km/h', windDirection: 'E', pressure: '1015 hPa', uvIndex: '6.1 (High)', visibility: '9.8 km', condition: 'Clear Plateau Sky' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 39.5, prevValue: 37.8, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory load for sensitive airways', source: 'Waluj-Chikalthana industrial corridors & highway dust' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 86.0, prevValue: 82.4, unit: 'µg/m³', limit: 45.0, impact: 'Mild throat irritation near arterial roads', source: 'Jalna Road construction and dry soil resuspension' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 37.4, prevValue: 35.6, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime oxidant baseline', source: 'Solar conversion of regional NOx' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 25.2, prevValue: 24.0, unit: 'ppb', limit: 53.0, impact: 'Low-to-moderate roadside irritation', source: 'Intercity diesel transport & urban corridors' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 7.8, prevValue: 7.5, unit: 'ppb', limit: 75.0, impact: 'Low ambient level', source: 'MIDC manufacturing boilers' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.94, prevValue: 0.90, unit: 'ppm', limit: 9.0, impact: 'Safe ambient range', source: 'Urban traffic emissions' }
    },
    stations: [
      { id: 'CSN-STA-01', name: 'More Chowk Waluj Observatory', coords: [19.8398, 75.2361], pm25: 43.4, pm10: 93.5, no2: 28.0, o3: 36.2, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB CAAQMS Analyzer' },
      { id: 'CSN-STA-02', name: 'Chikalthana MIDC Sensor', coords: [19.8732, 75.3821], pm25: 36.2, pm10: 79.0, no2: 23.1, o3: 38.4, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'kolhapur': {
    id: 'kolhapur', name: 'Kolhapur', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [16.7050, 74.2433],
    headline: 'Satisfactory Panchganga Basin Air Quality',
    description: 'Steady western Sahyadri breezes maintain clean-to-moderate air across Kolhapur with low urban particulate accumulation.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 25.4, tempF: 77.7, humidity: 56, windSpeedKmh: 13, windSpeed: '13 km/h', windDirection: 'W', pressure: '1015 hPa', uvIndex: '6.0 (High)', visibility: '12.5 km', condition: 'Breezy & Pleasant' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 26.8, prevValue: 28.0, unit: 'µg/m³', limit: 15.0, impact: 'Low-to-moderate respiratory impact', source: 'NH-48 commuter flow & Shiroli foundry belt' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 58.4, prevValue: 60.2, unit: 'µg/m³', limit: 45.0, impact: 'Minor dust irritation near arterial roads', source: 'Road dust & agricultural transport' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 33.6, prevValue: 32.0, unit: 'ppb', limit: 70.0, impact: 'Acceptable daytime oxidant baseline', source: 'Regional photochemical background' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 19.4, prevValue: 20.1, unit: 'ppb', limit: 53.0, impact: 'Minimal airway reactivity', source: 'Urban passenger and highway traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 5.8, prevValue: 6.0, unit: 'ppb', limit: 75.0, impact: 'Low baseline trace', source: 'Shiroli-Gokul Shirgaon industrial units' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.72, prevValue: 0.75, unit: 'ppm', limit: 9.0, impact: 'Safe ambient range', source: 'Local vehicle emissions' }
    },
    stations: [
      { id: 'KOP-STA-01', name: 'Shivaji University Observatory', coords: [16.6788, 74.2543], pm25: 24.5, pm10: 54.0, no2: 17.6, o3: 34.4, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB Reference Monitor' },
      { id: 'KOP-STA-02', name: 'Shiroli MIDC Corridor Node', coords: [16.7364, 74.2878], pm25: 30.2, pm10: 64.5, no2: 22.4, o3: 32.6, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'solapur': {
    id: 'solapur', name: 'Solapur', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [17.6599, 75.9064],
    headline: 'Moderate Dry Deccan Air Quality',
    description: 'Low regional humidity in the Bhima-Sina plain lifts coarse dust along highway corridors while daytime breezes prevent severe stagnation.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 27.6, tempF: 81.7, humidity: 42, windSpeedKmh: 11, windSpeed: '11 km/h', windDirection: 'ESE', pressure: '1015 hPa', uvIndex: '6.4 (High)', visibility: '10.0 km', condition: 'Dry & Sunny' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 34.8, prevValue: 33.1, unit: 'µg/m³', limit: 15.0, impact: 'Moderate respiratory sensitivity for vulnerable groups', source: 'Textile/Chincholi industrial zone & freight highways' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 81.5, prevValue: 78.2, unit: 'µg/m³', limit: 45.0, impact: 'Mild upper airway irritation from dry dust', source: 'Arid soil resuspension & NH-65 road dust' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 39.2, prevValue: 37.0, unit: 'ppb', limit: 70.0, impact: 'Moderate daytime oxidant level', source: 'Intense Deccan sunlight reacting with NOx' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 22.8, prevValue: 21.9, unit: 'ppb', limit: 53.0, impact: 'Low-to-moderate roadside irritation', source: 'Freight & urban commuter traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 7.6, prevValue: 7.2, unit: 'ppb', limit: 75.0, impact: 'Low regional background', source: 'Industrial boilers & regional power generation' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.86, prevValue: 0.82, unit: 'ppm', limit: 9.0, impact: 'Safe ambient concentration', source: 'Urban intersection traffic' }
    },
    stations: [
      { id: 'SSE-STA-01', name: 'Saat Rasta Civic Observatory', coords: [17.6645, 75.9012], pm25: 33.4, pm10: 79.0, no2: 22.0, o3: 39.6, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB CAAQMS Analyzer' },
      { id: 'SSE-STA-02', name: 'Akkalkot Road Industrial Node', coords: [17.6542, 75.9380], pm25: 37.2, pm10: 85.4, no2: 24.8, o3: 38.4, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'satara': {
    id: 'satara', name: 'Satara', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [17.6805, 74.0183],
    headline: 'Satisfactory Foothill Air Quality',
    description: 'Sahyadri foothill ventilation around Ajinkyatara maintains favorable ambient air quality with low background gases.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 24.8, tempF: 76.6, humidity: 52, windSpeedKmh: 12, windSpeed: '12 km/h', windDirection: 'W', pressure: '1016 hPa', uvIndex: '5.8 (High)', visibility: '14.0 km', condition: 'Clear Foothill Breeze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 22.4, prevValue: 23.6, unit: 'µg/m³', limit: 15.0, impact: 'Low respiratory burden for general population', source: 'NH-48 bypass traffic and local biomass' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 49.5, prevValue: 52.0, unit: 'µg/m³', limit: 45.0, impact: 'Minimal upper airway irritation', source: 'Highway road dust and agricultural movement' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 31.8, prevValue: 30.5, unit: 'ppb', limit: 70.0, impact: 'Clean daytime oxidant baseline', source: 'Natural foothill tropospheric chemistry' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 16.5, prevValue: 17.2, unit: 'ppb', limit: 53.0, impact: 'Negligible roadside risk', source: 'NH-48 commuter & freight flow' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 4.4, prevValue: 4.6, unit: 'ppb', limit: 75.0, impact: 'Sub-threshold ambient trace', source: 'Satara MIDC light industry' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.64, prevValue: 0.68, unit: 'ppm', limit: 9.0, impact: 'Clean ambient baseline', source: 'Local commuter traffic' }
    },
    stations: [
      { id: 'SAT-STA-01', name: 'Powai Naka Civic Sensor', coords: [17.6849, 74.0009], pm25: 21.8, pm10: 48.0, no2: 16.2, o3: 32.1, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB Reference Monitor' },
      { id: 'SAT-STA-02', name: 'Addl. Satara MIDC Node', coords: [17.6682, 74.0540], pm25: 24.0, pm10: 52.4, no2: 18.0, o3: 31.2, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'sangli': {
    id: 'sangli', name: 'Sangli', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [16.8524, 74.5815],
    headline: 'Satisfactory Krishna Basin Air Quality',
    description: 'Open Krishna river plain breezes disperse urban emissions effectively across Sangli and Miraj with moderate coarse dust.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 26.2, tempF: 79.2, humidity: 51, windSpeedKmh: 12, windSpeed: '12 km/h', windDirection: 'W', pressure: '1015 hPa', uvIndex: '6.1 (High)', visibility: '11.8 km', condition: 'Warm & Breezy' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 28.4, prevValue: 29.5, unit: 'µg/m³', limit: 15.0, impact: 'Moderate sensitivity only for prolonged heavy exertion', source: 'Sangli-Miraj urban traffic & Kupwad MIDC' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 63.0, prevValue: 65.2, unit: 'µg/m³', limit: 45.0, impact: 'Minor dust irritation along market roads', source: 'Agricultural market logistics and road dust' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 34.0, prevValue: 32.8, unit: 'ppb', limit: 70.0, impact: 'Acceptable daytime oxidant baseline', source: 'Regional photochemical processing' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 18.8, prevValue: 19.6, unit: 'ppb', limit: 53.0, impact: 'Low airway reactivity', source: 'Urban commuter & rail-link traffic' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 5.4, prevValue: 5.6, unit: 'ppb', limit: 75.0, impact: 'Minimal sulfur trace', source: 'Kupwad industrial estate & agro-processing' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.74, prevValue: 0.78, unit: 'ppm', limit: 9.0, impact: 'Safe ambient concentration', source: 'Local traffic combustion' }
    },
    stations: [
      { id: 'SGL-STA-01', name: 'Vishrambag Civic Station', coords: [16.8475, 74.5968], pm25: 26.8, pm10: 60.0, no2: 18.0, o3: 34.6, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB Reference Monitor' },
      { id: 'SGL-STA-02', name: 'Kupwad MIDC Perimeter', coords: [16.8748, 74.6312], pm25: 31.0, pm10: 68.5, no2: 20.5, o3: 33.2, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  },
  'ratnagiri': {
    id: 'ratnagiri', name: 'Ratnagiri', state: 'Maharashtra', country: 'India', timezone: 'IST',
    coords: [16.9902, 73.3120],
    headline: 'Clean Konkan Coastal Air',
    description: 'Consistent Arabian Sea coastal winds flush local emissions rapidly across Ratnagiri, maintaining clean ambient particulate levels.',
    lastUpdated: '2026-11-26T10:30:00+05:30', lastUpdatedLabel: 'Nov 26, 2026 • 10:30 IST',
    weather: { tempC: 29.0, tempF: 84.2, humidity: 69, windSpeedKmh: 17, windSpeed: '17 km/h', windDirection: 'WNW', pressure: '1013 hPa', uvIndex: '6.7 (High)', visibility: '16.5 km', condition: 'Clean Coastal Breeze' },
    pollutants: {
      pm25: { symbol: 'PM2.5', name: 'Fine Particulate Matter', value: 15.8, prevValue: 16.4, unit: 'µg/m³', limit: 15.0, impact: 'Low pulmonary burden; clean coastal profile', source: 'Marine sea-spray & light coastal traffic' },
      pm10: { symbol: 'PM10', name: 'Coarse Particulates', value: 34.2, prevValue: 36.0, unit: 'µg/m³', limit: 45.0, impact: 'Minimal upper airway irritation', source: 'Coastal aerosol and NH-66 traffic' },
      o3:   { symbol: 'O₃', name: 'Ground-level Ozone', value: 27.5, prevValue: 26.8, unit: 'ppb', limit: 70.0, impact: 'Clean coastal tropospheric level', source: 'Natural marine air chemistry' },
      no2:  { symbol: 'NO₂', name: 'Nitrogen Dioxide', value: 12.2, prevValue: 12.8, unit: 'ppb', limit: 53.0, impact: 'Negligible respiratory risk', source: 'Town commuter & harbor transit' },
      so2:  { symbol: 'SO₂', name: 'Sulfur Dioxide', value: 4.0, prevValue: 4.2, unit: 'ppb', limit: 75.0, impact: 'Trace coastal background', source: 'Mirkarwada harbor & Lote regional corridor' },
      co:   { symbol: 'CO', name: 'Carbon Monoxide', value: 0.48, prevValue: 0.50, unit: 'ppm', limit: 9.0, impact: 'Clean baseline', source: 'Light urban vehicles' }
    },
    stations: [
      { id: 'RTG-STA-01', name: 'Thiba Point Coastal Station', coords: [16.9854, 73.2858], pm25: 14.2, pm10: 31.0, no2: 11.0, o3: 28.0, status: 'Online', lastUpdated: 'Nov 26 • 10:25 IST', hardware: 'MPCB Coastal Monitor' },
      { id: 'RTG-STA-02', name: 'Mirjole MIDC Perimeter', coords: [17.0018, 73.3465], pm25: 17.6, pm10: 38.4, no2: 13.8, o3: 26.9, status: 'Online', lastUpdated: 'Nov 26 • 10:28 IST', hardware: 'AeroSensor PRO OPC' }
    ]
  }
};

window.AeroDataService = (function () {
  const hasHttpOrigin = typeof window !== 'undefined' && window.location && window.location.protocol && window.location.protocol.startsWith('http');
  const defaultBaseUrl = hasHttpOrigin
    ? window.location.origin
    : 'http://127.0.0.1:5000';
  const service = {
    // Automatically route through Flask Live Open-Meteo when served over HTTP(S);
    // keep zero-backend demo dataset when opened offline via file://.
    mode: hasHttpOrigin ? 'flask-live' : 'demo', // 'demo' | 'flask-demo' | 'flask-live'
    flaskBaseUrl: defaultBaseUrl,
    _cityCache: new Map(),
    _CITY_CACHE_TTL_MS: 45000,

    setMode(newMode) {
      if (this.mode !== newMode) this._cityCache.clear();
      this.mode = newMode;
    },
    setFlaskBaseUrl(url) {
      this._cityCache.clear();
      this.flaskBaseUrl = (url || defaultBaseUrl).replace(/\/+$/, '');
    },

    async getCapabilities() {
      try {
        const resp = await fetch(`${this.flaskBaseUrl}/health`, { signal: AbortSignal.timeout(4500) });
        if (!resp.ok) return null;
        return await resp.json();
      } catch (_) {
        return null;
      }
    },

    _buildRecommendations(aqi) {
      if (aqi === null || aqi === undefined) {
        return {
          outdoor: { status: 'Data Unavailable', desc: 'Check local reference stations before strenuous outdoor exercise.', class: 'neutral' },
          ventilation: { status: 'Assess Locally', desc: 'Ambient telemetry is currently unavailable.', class: 'neutral' },
          sensitive: { status: 'Standard Caution', desc: 'Follow personal respiratory symptom guidance.', class: 'neutral' },
          mask: { status: 'Situational', desc: 'Unable to advise without current particulate readings.', class: 'neutral' }
        };
      }
      if (aqi <= 50) {
        return {
          outdoor: { status: 'Ideal for Exercise', desc: 'Favorable air quality for walking, running, and outdoor recreation.', class: 'good' },
          ventilation: { status: 'Open Windows', desc: 'Outdoor air is clean; cross-ventilation is encouraged.', class: 'good' },
          sensitive: { status: 'Low Ambient Risk', desc: 'Sensitive groups can maintain normal outdoor routines.', class: 'good' },
          mask: { status: 'No Mask Needed', desc: 'Respirator masks are unnecessary under current conditions.', class: 'good' }
        };
      }
      if (aqi <= 100) {
        return {
          outdoor: { status: 'Acceptable Activity', desc: 'Generally comfortable; pace heavy exertion near busy corridors.', class: 'neutral' },
          ventilation: { status: 'Timed Ventilation', desc: 'Ventilate during breezy midday periods away from traffic peaks.', class: 'good' },
          sensitive: { status: 'Moderate Caution', desc: 'Sensitive individuals should monitor breathing during prolonged effort.', class: 'warning' },
          mask: { status: 'Optional Roadside', desc: 'Helpful only near dense slow-moving traffic.', class: 'neutral' }
        };
      }
      if (aqi <= 150) {
        return {
          outdoor: { status: 'Reduce Prolonged Effort', desc: 'Limit extended vigorous outdoor exercise near major roads.', class: 'warning' },
          ventilation: { status: 'Limit Window Opening', desc: 'Keep traffic-facing windows shut during commute hours.', class: 'warning' },
          sensitive: { status: 'Limit Outdoor Time', desc: 'Children, older adults, and asthma patients should prefer indoor activity.', class: 'alert' },
          mask: { status: 'N95 for Sensitive', desc: 'Well-fitted N95/FFP2 recommended for sensitive individuals outdoors.', class: 'warning' }
        };
      }
      return {
        outdoor: { status: 'Move Activity Indoors', desc: 'Avoid strenuous outdoor exertion until particulate dispersion improves.', class: 'alert' },
        ventilation: { status: 'Seal & Filter Air', desc: 'Keep windows closed and run HEPA air filtration indoors if available.', class: 'alert' },
        sensitive: { status: 'High Caution', desc: 'Vulnerable groups should remain indoors with rescue medication accessible.', class: 'alert' },
        mask: { status: 'N95 / FFP2 Advised', desc: 'Wear a well-fitted N95/FFP2 respirator when stepping outdoors.', class: 'alert' }
      };
    },

    buildLocalCityTelemetry(cityId, standard = 'epa') {
      const base = window.AERO_DEMO_CITIES[cityId] || window.AERO_DEMO_CITIES['new-york'];
      const vals = {};
      for (const k of ['pm25', 'pm10', 'o3', 'no2', 'so2', 'co']) {
        vals[k] = base.pollutants[k] ? base.pollutants[k].value : null;
      }
      const aqiRes = window.AeroAqiEngine.compute(vals, standard);

      const pollutants = {};
      for (const [k, p] of Object.entries(base.pollutants)) {
        const pct = (p.value !== null && p.limit) ? Math.round((p.value / p.limit) * 100) : null;
        const delta = (p.value !== null && p.prevValue !== undefined) ? Math.round((p.value - p.prevValue) * 100) / 100 : null;
        const trendDirection = delta === null ? 'flat' : (delta > 0.05 ? 'up' : (delta < -0.05 ? 'down' : 'flat'));
        let status = 'Optimal', color = '#16A34A';
        if (p.value === null) { status = 'Unavailable'; color = '#71717A'; }
        else if (p.value > p.limit * 2) { status = 'High'; color = '#DC2626'; }
        else if (p.value > p.limit) { status = 'Elevated'; color = '#EA580C'; }
        else if (p.value > p.limit * 0.7) { status = 'Moderate'; color = '#D97706'; }
        pollutants[k] = { ...p, percent: pct, trendDelta: delta, trendDirection, status, color };
      }

      const stations = (base.stations || []).map(st => {
        if (st.status === 'Offline') {
          return { ...st, aqi: null, category: 'Unavailable', statusClass: 'status-unavailable', color: '#71717A', data_mode: 'unavailable' };
        }
        const stRes = window.AeroAqiEngine.compute({ pm25: st.pm25, pm10: st.pm10, no2: st.no2, o3: st.o3 }, standard);
        return { ...st, aqi: stRes.aqi, category: stRes.category, statusClass: stRes.statusClass, color: stRes.color, data_mode: 'demo' };
      });

      const alerts = [];
      if (aqiRes.aqi !== null && aqiRes.aqi > 150) {
        alerts.push({ id: 'a1', severity: 'critical', kind: 'measured', title: `High Pollution Advisory • ${base.name}`, message: `Calculated ${standard.toUpperCase()} AQI is ${aqiRes.aqi} (${aqiRes.category}), driven by ${aqiRes.dominantPollutant}.` });
      } else if (aqiRes.aqi !== null && aqiRes.aqi > 100) {
        alerts.push({ id: 'a2', severity: 'warning', kind: 'measured', title: `Sensitive Group Watch • ${base.name}`, message: `AQI ${aqiRes.aqi} (${aqiRes.category}) exceeds sensitive thresholds.` });
      }
      if (pollutants.pm25.trendDirection === 'up' && pollutants.pm25.trendDelta >= 3) {
        alerts.push({ id: 'a3', severity: 'warning', kind: 'measured', title: 'Rising PM2.5 Concentration', message: `PM2.5 rose +${pollutants.pm25.trendDelta} µg/m³ compared to previous reading.` });
      }
      const offlineOrStale = stations.filter(s => s.status === 'Offline' || s.status === 'Stale');
      if (offlineOrStale.length > 0) {
        alerts.push({ id: 'a4', severity: 'info', kind: 'system', title: `${offlineOrStale.length} Station(s) Offline/Stale`, message: `Delayed or unavailable feed at: ${offlineOrStale.map(s => s.name).join(', ')}.` });
      }
      alerts.push({ id: 'a5', severity: 'info', kind: 'system', title: 'Demo Simulation Dataset Active', message: 'Displaying curated baseline telemetry. Switch to Live Providers in Settings for Open-Meteo.' });

      const pm25Val = vals.pm25;
      const whoComparison = pm25Val !== null
        ? `${Math.round(((pm25Val - 15) / 15) * 100)}% vs WHO 24h (15 µg/m³)`
        : 'Unavailable';

      return {
        ...base,
        data_mode: 'demo',
        data_source: 'AeroPulse Curated Simulation Dataset',
        freshness: 'Simulated Baseline Snapshot',
        aqi: aqiRes.aqi,
        standard,
        status: aqiRes.category,
        statusClass: aqiRes.statusClass,
        statusColor: aqiRes.color,
        healthInterpretation: aqiRes.healthInterpretation,
        aqiLimitations: aqiRes.limitation,
        subIndices: aqiRes.subIndices,
        primaryPollutant: aqiRes.dominantPollutant || 'Unavailable',
        whoComparison,
        recommendations: this._buildRecommendations(aqiRes.aqi),
        pollutants,
        stations,
        alerts
      };
    },

    async getCityData(cityId, standard = 'epa', options = {}) {
      if (this.mode === 'flask-demo' || this.mode === 'flask-live') {
        const cacheKey = `${this.mode}:${cityId}:${standard}`;
        if (!options.bypassCache) {
          const cached = this._cityCache.get(cacheKey);
          if (cached && (Date.now() - cached.ts) < this._CITY_CACHE_TTL_MS) {
            return cached.data;
          }
        }
        const src = this.mode === 'flask-live' ? 'live' : 'demo';
        const timeoutSignal = AbortSignal.timeout(15000);
        const signal = options.signal && typeof AbortSignal.any === 'function'
          ? AbortSignal.any([options.signal, timeoutSignal])
          : (options.signal || timeoutSignal);
        try {
          const resp = await fetch(`${this.flaskBaseUrl}/api/aqi/current?city=${encodeURIComponent(cityId)}&standard=${encodeURIComponent(standard)}&source=${src}`, {
            headers: { Accept: 'application/json' },
            signal
          });
          if (resp.ok) {
            const payload = await resp.json();
            if (payload && payload.data_mode !== 'unavailable') {
              this._cityCache.set(cacheKey, { ts: Date.now(), data: payload });
            }
            return payload;
          }
        } catch (err) {
          if (options.signal?.aborted || err?.name === 'AbortError' && options.signal?.aborted) {
            return { _aborted: true };
          }
          if (this.mode === 'flask-live') {
            return {
              ...this.buildLocalCityTelemetry(cityId, standard),
              data_mode: 'unavailable',
              data_source: 'Flask Backend Unreachable',
              freshness: 'Connection Failed',
              aqi: null,
              status: 'Unavailable',
              statusClass: 'status-unavailable',
              statusColor: '#71717A',
              healthInterpretation: `Could not reach Flask backend at ${this.flaskBaseUrl}. Start backend/app.py or switch to Demo Mode.`,
              primaryPollutant: 'Unavailable',
              whoComparison: 'Unavailable',
              recommendations: this._buildRecommendations(null),
              alerts: [{ id: 'err', severity: 'warning', kind: 'system', title: 'Backend Unreachable', message: `Failed to connect to ${this.flaskBaseUrl}. Live data is unavailable.` }]
            };
          }
        }
      }
      return this.buildLocalCityTelemetry(cityId, standard);
    },

    async getHistoryAndForecast(cityId, range = '24h', standard = 'epa', options = {}) {
      if (this.mode === 'flask-demo' || this.mode === 'flask-live') {
        const src = this.mode === 'flask-live' ? 'live' : 'demo';
        const timeoutSignal = AbortSignal.timeout(15000);
        const signal = options.signal && typeof AbortSignal.any === 'function'
          ? AbortSignal.any([options.signal, timeoutSignal])
          : (options.signal || timeoutSignal);
        try {
          const resp = await fetch(`${this.flaskBaseUrl}/api/aqi/history?city=${encodeURIComponent(cityId)}&range=${encodeURIComponent(range)}&standard=${encodeURIComponent(standard)}&source=${src}`, {
            signal
          });
          if (resp.ok) return await resp.json();
        } catch (err) {
          if (options.signal?.aborted) return { _aborted: true };
          if (this.mode === 'flask-live') {
            return {
              city: cityId, data_mode: 'unavailable',
              error: `Backend unreachable at ${this.flaskBaseUrl}`,
              historical: { labels: [], aqi: [], pm25: [], pm10: [], diurnal_labels: [], diurnal_pm25: [], data_mode: 'unavailable', source: 'Unavailable' },
              forecast: { labels: [], aqi: [], lower: [], upper: [], data_mode: 'unavailable', source: 'Unavailable', uncertainty_note: 'Backend unreachable.' }
            };
          }
        }
      }
      // Local Demo History & Forecast matching backend/forecast_engine.py
      const city = this.buildLocalCityTelemetry(cityId, standard);
      const currAqi = city.aqi || 50;
      const basePm25 = city.pollutants.pm25.value || 12;
      const basePm10 = city.pollutants.pm10.value || 24;

      let histLabels, factors;
      if (range === '7d') {
        histLabels = ['Day -6', 'Day -5', 'Day -4', 'Day -3', 'Day -2', 'Yesterday', 'Today'];
        factors = [0.92, 0.96, 1.08, 1.03, 0.89, 0.95, 1.00];
      } else if (range === '30d') {
        histLabels = ['W-4', 'W-3', 'W-2', 'W-1', 'Current Wk'];
        factors = [0.90, 1.04, 0.97, 0.93, 1.00];
      } else {
        histLabels = ['00:00', '03:00', '06:00', '09:00', '12:00', '15:00', '18:00', 'Now'];
        factors = [0.88, 0.82, 0.89, 1.04, 1.08, 1.02, 0.96, 1.00];
      }

      const fcLabels = ['+3h', '+6h', '+9h', '+12h', '+15h', '+18h', '+21h', '+24h'];
      const fcFactors = [1.04, 1.09, 1.06, 0.98, 0.92, 0.90, 0.95, 0.99];
      const fcAqi = [], fcLower = [], fcUpper = [];
      fcFactors.forEach((f, idx) => {
        const pt = Math.max(5, Math.round(currAqi * f));
        const spread = Math.round(Math.max(4, pt * (0.07 + idx * 0.02)));
        fcAqi.push(pt);
        fcLower.push(Math.max(0, pt - spread));
        fcUpper.push(pt + spread);
      });

      const diurnalFactors = [0.85, 0.78, 0.90, 1.12, 1.04, 0.98, 1.16, 0.95];
      return {
        city: cityId,
        city_name: city.name,
        standard,
        timeframe: range,
        data_mode: 'demo',
        generated_at: new Date().toISOString(),
        historical: {
          labels: histLabels,
          aqi: factors.map(f => Math.max(5, Math.round(currAqi * f))),
          pm25: factors.map(f => Math.round(basePm25 * f * 10) / 10),
          pm10: factors.map(f => Math.round(basePm10 * f * 10) / 10),
          diurnal_labels: ['00h', '03h', '06h', '09h', '12h', '15h', '18h', '21h'],
          diurnal_pm25: diurnalFactors.map(f => Math.round(basePm25 * f * 10) / 10),
          data_mode: 'demo_historical',
          source: 'AeroPulse Simulated Historical Series'
        },
        forecast: {
          labels: fcLabels,
          aqi: fcAqi,
          lower: fcLower,
          upper: fcUpper,
          horizon_hours: 24,
          generated_at: new Date().toISOString(),
          data_mode: 'demo_forecast',
          source: 'AeroPulse Demo Diurnal Projection (Illustrative Only)',
          uncertainty_note: 'Shaded band shows illustrative spread widening over the 24h horizon; not a calibrated statistical confidence interval or guaranteed outcome.'
        }
      };
    },

    async sendChatMessage(prompt, activeCityId, standard = 'epa', history = [], sessionId = null) {
      const hasHttpOrigin = typeof window !== 'undefined' && window.location && window.location.protocol && window.location.protocol.startsWith('http');
      const shouldTryFlask = this.mode === 'flask-demo' || this.mode === 'flask-live' || (this.mode !== 'demo' && hasHttpOrigin);
      if (shouldTryFlask) {
        const src = this.mode === 'flask-live' ? 'live' : 'demo';
        try {
          const resp = await fetch(`${this.flaskBaseUrl}/api/assistant/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              message: prompt,
              city: activeCityId,
              standard,
              source: src,
              history: Array.isArray(history) ? history.slice(-12) : [],
              session_id: sessionId
            }),
            signal: AbortSignal.timeout(65000)
          });
          const data = await resp.json().catch(() => null);
          if (resp.ok && data) {
            return { ...data, ok: true };
          }
          if (data && (data.error || data.mode === 'error')) {
            return {
              ...data,
              ok: false,
              mode: 'error',
              httpStatus: resp.status
            };
          }
          return {
            ok: false,
            mode: 'error',
            error_code: resp.status === 429 ? 'rate_limit' : (resp.status === 503 ? 'service_unavailable' : 'upstream_error'),
            error: `AI Copilot request failed (HTTP ${resp.status}). Please try again.`,
            retryable: resp.status >= 500 || resp.status === 429,
            httpStatus: resp.status
          };
        } catch (err) {
          const isTimeout = err && (err.name === 'TimeoutError' || err.name === 'AbortError');
          return {
            ok: false,
            mode: 'error',
            error_code: isTimeout ? 'timeout' : 'backend_unreachable',
            error: isTimeout
              ? 'AI Copilot request timed out waiting for the Flask backend. Please retry shortly.'
              : `Could not reach the Flask AI Copilot endpoint at ${this.flaskBaseUrl}. Verify the Flask server is running.`,
            retryable: true,
            httpStatus: isTimeout ? 504 : 503
          };
        }
      }
      return { ...this._localGroundedReply(prompt, activeCityId, standard, history), ok: true };
    },

    _localGroundedReply(prompt, activeCityId, standard, history = []) {
      const clean = (prompt || '').trim();
      const p = clean.toLowerCase();
      const active = this.buildLocalCityTelemetry(activeCityId, standard);

      const isGreeting = /^(?:(?:hi+|hello+|hey+|heya|yo|good\s+(?:morning|afternoon|evening)|howdy|greetings)(?:\s+there)?(?:\s*[,!.]\s*|\s+)?)?(?:how\s+are\s+you(?:\s+doing)?|how'?s\s+it\s+going|what'?s\s+up|thank\s*you|thanks|bye|who\s+are\s+you|what\s+can\s+you\s+do|hi+|hello+|hey+|good\s+(?:morning|afternoon|evening))[!?.]*$/i.test(clean);
      const isClarifyOnly = /^(?:\?+|!+|\.+|hmm+|help|more|details|what|why|how)[!?.]*$/i.test(clean) && history.length === 0;
      const envKeywords = ['aqi', 'air quality', 'pollution', 'pollutant', 'pm2.5', 'pm25', 'pm 2.5', 'pm10', 'no2', 'o3', 'ozone', 'so2', 'co ', 'smog', 'haze', 'forecast', 'trend', 'precaution', 'mask', 'n95', 'outdoor', 'exercise', 'asthma', 'ventilat', 'wind', 'humidity', 'station', 'compare'];
      const mentioned = Object.keys(window.AERO_DEMO_CITIES)
        .filter(cid => new RegExp(`\\b${window.AERO_DEMO_CITIES[cid].name.toLowerCase()}\\b`).test(p))
        .map(cid => this.buildLocalCityTelemetry(cid, standard));

      const hasEnvSignal = mentioned.length > 0 || envKeywords.some(k => p.includes(k));
      const wantsSimplify = /\b(?:simpler|more\s+simply|simplify|eli5|shorter|plain\s+english)\b/i.test(clean);

      if (isGreeting && !hasEnvSignal) {
        return {
          reply: `Hello! I'm **AeroPulse AI Copilot** (running in **DEMO AI MODE**).\n\nI can inspect air quality in **${active.name}**, compare cities like Pune and Mumbai, explain pollutants, or suggest outdoor precautions. Configure \`GEMINI_API_KEY\` on the Flask backend for full Google Gemini intelligence.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (isClarifyOnly) {
        return {
          reply: `Could you clarify what you'd like to know? For example, try asking *"Why is the AQI in ${active.name} at this level?"* or *"Compare Pune and Mumbai"*.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (wantsSimplify && history.length > 0) {
        const target = mentioned[0] || active;
        return {
          reply: `**In simpler terms:** Right now in **${target.name}** (DEMO DATA), the air quality index is **${target.aqi} (${target.status})**, driven mainly by **${target.primaryPollutant}**.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (!hasEnvSignal) {
        return {
          reply: `**DEMO AI MODE Notice:** Full open-domain reasoning for *"${clean.slice(0, 70)}"* requires a live Gemini backend connection (\`GEMINI_API_KEY\`).\n\nStart the Flask backend with \`GEMINI_API_KEY\` configured to unlock general AI conversation—or ask me about city AQI, pollutants, forecasts, or comparisons anytime.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      const otherCities = mentioned.filter(m => m.id !== activeCityId);
      if ((p.includes('compare') || p.includes(' vs ') || p.includes('difference')) && otherCities.length > 0) {
        const other = otherCities[0];
        return {
          reply: `**City Comparison (DEMO DATA • ${standard.toUpperCase()} Standard)**\n\n- **${active.name}** (${active.lastUpdatedLabel}): AQI **${active.aqi}** (${active.status}), main contributor **${active.primaryPollutant}**, PM2.5 **${active.pollutants.pm25.value} µg/m³**.\n- **${other.name}** (${other.lastUpdatedLabel}): AQI **${other.aqi}** (${other.status}), main contributor **${other.primaryPollutant}**, PM2.5 **${other.pollutants.pm25.value} µg/m³**.\n\nBoth cities are evaluated using the same **${standard.toUpperCase()}** formula.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (otherCities.length > 0 && !p.includes(active.name.toLowerCase())) {
        const target = otherCities[0];
        return {
          reply: `**${target.name} Air Quality (DEMO DATA • ${target.lastUpdatedLabel})**\n\n- **AQI (${standard.toUpperCase()}):** ${target.aqi} (${target.status})\n- **Primary Pollutant:** ${target.primaryPollutant}\n- **PM2.5:** ${target.pollutants.pm25.value} µg/m³ | **PM10:** ${target.pollutants.pm10.value} µg/m³ | **NO2:** ${target.pollutants.no2.value} ppb`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (p.includes('pm2.5') || p.includes('pm25') || p.includes('pm 2.5')) {
        return {
          reply: `**What is PM2.5?**\n\nPM2.5 refers to airborne fine particulate matter **2.5 micrometers or smaller** in diameter, small enough to reach deep lung airways.\n\n- **In ${active.name}** (DEMO DATA • ${active.lastUpdatedLabel}): PM2.5 is **${active.pollutants.pm25.value} µg/m³** (WHO 24h target is 15 µg/m³).\n- **Index vs Concentration:** \`µg/m³\` measures physical mass per cubic meter of air, while AQI (${active.aqi}) is a normalized index scale.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (p.includes('contributing') || p.includes('dominant') || p.includes('why') || p.includes('high') || p.includes('trend') || p.includes('forecast')) {
        const pm = active.pollutants.pm25;
        const trendStr = pm.trendDelta !== null ? ` (PM2.5 changed by ${pm.trendDelta > 0 ? '+' : ''}${pm.trendDelta} µg/m³ vs prior snapshot)` : '';
        return {
          reply: `**Current Air Quality Drivers in ${active.name}** (DEMO DATA • ${active.lastUpdatedLabel})\n\n- **Overall Index:** ${active.aqi} (${active.status}, ${standard.toUpperCase()})\n- **Main Contributing Pollutant:** ${active.primaryPollutant}${trendStr}\n- **Key Readings:** PM2.5 ${pm.value} µg/m³, PM10 ${active.pollutants.pm10.value} µg/m³, NO2 ${active.pollutants.no2.value} ppb, O3 ${active.pollutants.o3.value} ppb\n- **Weather Context:** Wind ${active.weather.windSpeed} ${active.weather.windDirection}, Humidity ${active.weather.humidity}%.`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      if (p.includes('precaution') || p.includes('outdoor') || p.includes('exercise') || p.includes('asthma') || p.includes('mask')) {
        return {
          reply: `**General Precautions for ${active.name}** (DEMO DATA • ${active.lastUpdatedLabel})\n\n- **Current Reading:** AQI **${active.aqi}** (${active.status})\n- **Outdoor Activity:** ${active.recommendations.outdoor.desc}\n- **Ventilation:** ${active.recommendations.ventilation.desc}\n\n_Informational only — does not diagnose, treat, or replace clinical care._`,
          model: 'AeroPulse-Demo-AI',
          mode: 'demo',
          gemini_configured: false
        };
      }

      return {
        reply: `**${active.name} Air Quality Summary** (DEMO DATA • ${active.lastUpdatedLabel})\n\n- **${standard.toUpperCase()} AQI:** ${active.aqi} (${active.status})\n- **Primary Driver:** ${active.primaryPollutant}\n- **PM2.5:** ${active.pollutants.pm25.value} µg/m³ | **PM10:** ${active.pollutants.pm10.value} µg/m³ | **NO2:** ${active.pollutants.no2.value} ppb`,
        model: 'AeroPulse-Demo-AI',
        mode: 'demo',
        gemini_configured: false
      };
    },

    async getDatabaseHealth(url) {
      const clean = (url || this.flaskBaseUrl).replace(/\/+$/, '');
      try {
        const resp = await fetch(`${clean}/api/health/database`, { signal: AbortSignal.timeout(3000) });
        const payload = await resp.json().catch(() => null);
        return { httpStatus: resp.status, ...(payload || { connected: false }) };
      } catch {
        return { configured: false, connected: false, error: 'Backend unreachable' };
      }
    },

    async testConnection(url) {
      const clean = (url || this.flaskBaseUrl).replace(/\/+$/, '');
      try {
        const resp = await fetch(`${clean}/health`, { signal: AbortSignal.timeout(3000) });
        if (!resp.ok) return { ok: false };
        const health = await resp.json();
        const db = await this.getDatabaseHealth(clean);
        return { ok: true, ...health, database: db };
      } catch {
        return { ok: false };
      }
    }
  };
  return service;
})();
