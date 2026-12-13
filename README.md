# Portal Saúde & Bem-Estar

Aplicação web monolítica em Flask (Jinja2) com banco no Firebase Firestore: cálculo de IMC e % de gordura (Deurenberg), histórico de medidas com foto, metas, gráfico evolutivo (Chart.js) e painel administrativo.

## Estrutura

```
config/    settings.py (SECRET_KEY, uploads) e firebase_config.py (firebase-admin)
services/  auth_service.py, saude_service.py, tracking_service.py
routes/    public_routes.py, auth_routes.py, user_routes.py, admin_routes.py (Blueprints)
utils/     decorators.py (@login_required 401, @admin_required 403), uploads.py, formatacao.py, recursos.py
templates/ base.html, header.html, index, sobre, login, register, dashboard, profile, admin_dashboard
static/    css/, js/ (auth.js, charts.js), images/, uploads/evolucao/<user_id>/<historico_id>.<ext>
tests/     testes com um Firestore falso em memória
```

## Rodando localmente

```
pip install -r requirements.txt
flask --debug run
```

1. No console do Firebase: Configurações do projeto > Contas de serviço > Gerar nova chave privada.
2. Salve o JSON como `firebase-credentials.json` na raiz (já está no `.gitignore`) **ou** defina `FIREBASE_CREDENTIALS_JSON` com o conteúdo do arquivo.
3. Na primeira execução o app gera `SECRET_KEY` e a senha do administrador padrão (`admin@portal.com`) no `.env`, e cria esse administrador no Firestore.

## Testes

```
python -m unittest discover -s tests -v
```

## Deploy

**Render**: Procfile `web: gunicorn app:app`. Cadastre `SECRET_KEY`, `ADMIN_SENHA` e `FIREBASE_CREDENTIALS_JSON` nas variáveis de ambiente. No plano gratuito o disco é efêmero: as fotos enviadas somem quando o container reinicia (as imagens quebradas caem no avatar padrão).

**Vercel**: `vercel.json` já direciona `/(.*)` para `app.py`. O disco da Vercel é somente leitura, então o envio de fotos não funciona lá.