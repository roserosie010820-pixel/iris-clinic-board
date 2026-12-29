# ClinicSign Board (IRIS 5 Hackathon)
Two-way clinic/front-desk communication board for Deaf patients.
- Patient signs to camera / uploads clip -> Sign-Speak IRIS 5 API (POST https://api.sign-speak.com/recognize-sign, model iris.5.glance, X-api-key header, base64 payload) -> large-caption English on board.
- Staff types reply -> large text + optional TTS (browser speechSynthesis); quick-phrase buttons for intake (pain scale, allergies, insurance, wait time).
- Privacy: clips processed per-request, not stored server-side; demo mode works without key (typed/sample input) so judges can try instantly.
## Run
SIGN_SPEAK_API_KEY=... python3 server.py  # http://localhost:8787
Without key: demo mode, recognition endpoint returns sample text clearly labeled DEMO.
## Submit checklist
- [ ] API key from client.sign-speak.com portal (老大本人登录创建, $100 credit已到账)
- [ ] Real ASL clip test, record latency/accuracy
- [ ] Deploy live link free for judges through 2027-01-05
- [ ] Demo video <=3min, form: pitch/description/what's new/API integration/technical validation
- [ ] Submit by internal 2026-12-30 20:00 CST (official 2027-01-01 12:59 CST), submission unchangeable - check before send

## Deploy (prepared 2026-12-28)
- `PORT` env honored, `/healthz` for platform checks, Dockerfile + fly.toml ready.
- Fly.io: `fly launch --copy-config` (rename app if taken) -> `fly secrets set SIGN_SPEAK_API_KEY=...` (老大本人填，不进聊天/文件) -> `fly deploy` -> `curl https://<app>.fly.dev/healthz` expect demo:false.
- Camera capture (MediaRecorder 5s) + upload both work; errors return JSON, clip cap ~22MB.
