# `/etc/opl-eval/routes.d` — Declarative Per-Project Caddy Snippets

Files in this directory (`<slug>.caddy`) are managed exclusively by `opl-eval-ctl reconcile` with fail-closed validation (`stage -> caddy validate -> atomic replace -> systemctl reload caddy`).

Example generated snippet (Track A `survey`, port `8800`; or Track B `app`, port `18100–18199`):

```caddyfile
handle /sample-survey {
	redir * /sample-survey/ 308
}
handle /sample-survey/* {
	reverse_proxy 127.0.0.1:8800
}
```
