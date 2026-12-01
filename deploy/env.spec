# What the production .env must and must not hold for this version; deploy/deploy.sh checks the
# .env against the spec of the tag it deploys, before anything stops.
#
#   NAME          required: set and not empty (a deploy stops without it)
#   ?NAME         recommended: a warning when unset
#   !NAME         forbidden: a deploy stops when it is set
#   !NAME=value   forbidden value
#
# The compose file sets POSTGRES_HOST, REDIS_HOST, MEDIA_ROOT and TAG itself; the deploy writes TAG.
# Also checked, whatever this file says: no *_URL or *_URI on localhost, signing secrets of at least
# 32 characters (config/settings.py).

# config.settings.REQUIRED_ENV_VARS (tests/test_config.py keeps them here)
FLASK_AUTH_SECRET
POSTGRES_USER
POSTGRES_PASSWORD
POSTGRES_DB

# Discord: login, bot, slash commands
DISCORD_CLIENT_ID
DISCORD_CLIENT_SECRET
DISCORD_BOT_TOKEN
DISCORD_PUBLIC_KEY
DISCORD_GUILD_ID

# Unset, it is HelloAsso's sandbox (config/settings.py): https://api.helloasso.com in production
HELLOASSO_API_BASE

?JWT_SECRET_KEY
?SITE_PREVIEW_SECRET
?DISCORD_ERROR_WEBHOOK_URL
?GA_MEASUREMENT_ID
?HELLOASSO_CLIENT_ID
?HELLOASSO_CLIENT_SECRET
?HELLOASSO_ORGANIZATION_SLUG
?MEMBERS_CHANNEL_ID

# Local development, tests and 1.x only
!COMPOSE_FILE
!QM_E2E
!DISCORD_REDIRECT_URI
!QM_SESSION_COOKIE_SECURE=0
!HELLOASSO_API_BASE=https://api.helloasso-sandbox.com
