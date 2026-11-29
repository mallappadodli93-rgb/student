/* Smart Student Buddy — Service Worker for PWA Notifications */

self.addEventListener("install", (event) => {
    event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener("notificationclick", (event) => {
    const notification = event.notification;
    const data = notification.data || {};
    const action = event.action || "open";
    notification.close();

    event.waitUntil(
        (async () => {
            const eventId = data.event_id;
            if (eventId && (action === "snooze" || action === "complete" || action === "start")) {
                try {
                    await fetch(`/api/notifications/${eventId}/action`, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ action }),
                    });
                } catch (_err) {
                    /* Client UI will sync on focus */
                }
            }

            const targetUrl = action === "start" ? "/focus" : "/notifications";
            const allClients = await self.clients.matchAll({
                type: "window",
                includeUncontrolled: true,
            });

            for (const client of allClients) {
                if ("focus" in client) {
                    await client.focus();
                    client.postMessage({
                        type: "SSB_NOTIFICATION_ACTION",
                        action,
                        event_id: eventId,
                    });
                    if (action === "start" && "navigate" in client) {
                        await client.navigate("/focus");
                    }
                    return;
                }
            }

            if (self.clients.openWindow) {
                await self.clients.openWindow(targetUrl);
            }
        })()
    );
});
