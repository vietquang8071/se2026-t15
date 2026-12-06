const channelName = "meeting-minutes-session";

export function subscribeToSessionChanges(onChange: () => void) {
  const channel = new BroadcastChannel(channelName);
  channel.addEventListener("message", onChange);
  return () => channel.close();
}

export function announceSessionChange() {
  const channel = new BroadcastChannel(channelName);
  channel.postMessage("changed");
  channel.close();
}
