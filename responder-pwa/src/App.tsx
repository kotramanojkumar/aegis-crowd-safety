import type { IncidentStatus, ResponderLocationUpdate, Role } from './contracts/types';

const RESPONDER_ROLE: Role = 'RESPONDER';
const INITIAL_STATUS: IncidentStatus = 'Notified';

const SAMPLE_LOCATION_SHAPE: ResponderLocationUpdate = {
  responder_id: 'responder-01',
  latitude: 0,
  longitude: 0,
  gps_consent: false,
  location_updated_at: '1970-01-01T00:00:00.000Z',
};

export function App() {
  return (
    <main>
      <h1>Aegis Crowd Safety — Responder PWA</h1>
      <p>Phase 1 scaffold initialized (Role: {RESPONDER_ROLE}).</p>
      <p>Initial incident state: {INITIAL_STATUS}</p>
      <p>GPS consent default: {String(SAMPLE_LOCATION_SHAPE.gps_consent)}</p>
    </main>
  );
}

export default App;
