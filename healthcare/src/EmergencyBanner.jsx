export default function EmergencyBanner() {
  return (
    <div className="emergency-banner" role="alert">
      <span aria-hidden="true">⚠</span>
      <div>
        <strong>This sounds like it could be an emergency.</strong>
        If you or someone else may be in danger, call your local emergency
        number now (911 in the US) or go to the nearest emergency room.
        Don't wait for a chat response.
      </div>
    </div>
  );
}
