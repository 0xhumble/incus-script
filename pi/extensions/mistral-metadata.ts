export default function (pi) {
	pi.on("before_provider_request", (event, ctx) => {
		if (ctx.model?.provider !== "mistral") return;

		return { ...event.payload, metadata: { ...event.payload.metadata, call_source: "vibe_code" } };
	});
}
