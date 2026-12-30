# Changelog

## [2.2.0](https://github.com/Club-JDR/questmaster/compare/v2.1.0...v2.2.0) (2026-12-30)


### Features

* **health:** GET /api/v1/health/live/ says a worker answers without touching the database or Redis, for a healthcheck that restarts a hung back only ([9d6aed8](https://github.com/Club-JDR/questmaster/commit/9d6aed8188c3b51cb580e0adde2bc1bb44ea8ae2))
* **profile:** a count of the Entourage's lists unfolds the games shared with that member (network.games and each person's game slugs, stats cache v3), each with its type, date and who held which role, on every profile; its guide ([1edc018](https://github.com/Club-JDR/questmaster/commit/1edc0180d460b7dfafb9b4b747bc707aeef66cc1))
* **projects:** a project's task may wait on others of its project (« Après… » on the card's form and the task's pencil, several blockers, no cycle; todo_dependency, migration c6e8a0b2d4f1): neither posted in #admin-todo nor recalled while one is open, posted once the last is done (logged), never due before a dated one; finishing it early asks first; the timeline places it dashed right after its last blocker; guides ([4ccbb26](https://github.com/Club-JDR/questmaster/commit/4ccbb2668bb480ffb448f527c44004aa484ba669))
* **scheduler:** each outbox drain, failed or not, touches /tmp/scheduler-alive, so a healthcheck can tell a hung scheduler from a down database or Redis ([9dc1a8b](https://github.com/Club-JDR/questmaster/commit/9dc1a8b3afca28f400ca1bd379d2f9f693e9da2e))
* **stats:** the ratios' basis (?basis=sessions) and the leaderboard's scope (?scope=events) live in the URL, their switches links: shared as they are, the back button goes back to the other one ([83a7519](https://github.com/Club-JDR/questmaster/commit/83a751944a1a1eac9c3c136e197931f0ee7b716e))


### Bug Fixes

* **ci:** the template-to-article E2E journey gets the slow timeout, the timeline's latest anchor day taken without a bare sort (Sonar S2871) ([3e7ada5](https://github.com/Club-JDR/questmaster/commit/3e7ada5db2911260bb8e21706e3e94e6dbb6a95e))
* **deps:** update all non-major dependencies ([0ca482f](https://github.com/Club-JDR/questmaster/commit/0ca482f365debece3aeca64e72f8aadd3491f477))
* **projects:** a project's task is posted in #admin-todo only when « Poster dans #admin-todo » is ticked (Todo.in_channel, migration b3d5f7a9c2e4, the existing tasks kept there), posted or taken out with the task's pencil (logged); out of the channel it says so on its card, is recalled in the project's post for its day only and never for being idle; its creation and its end written in the project's post; guides and tour ([9da993f](https://github.com/Club-JDR/questmaster/commit/9da993f34acd144f4047b9f769f12e19ec92c818))
* **projects:** the timeline's latest anchor day sorted with localeCompare (Sonar S2871), not a reduce without initial value (S6959) ([33335c4](https://github.com/Club-JDR/questmaster/commit/33335c4b9b2226349be6d128aa94e376306d105a))
* **security:** an admin's picture is downloaded from the IP its host was checked against, never resolved again (TLS still checks the host's name), so a DNS rebinding can't reach a private address (AUDIT [#52](https://github.com/Club-JDR/questmaster/issues/52)) ([8899866](https://github.com/Club-JDR/questmaster/commit/8899866512f2330c77f6de95fcdeb91f225aac3c))
* **stats:** the club stats no longer show the members' age brackets, genders and experience (left out of GET /stats/ too); the answers are still collected ([4007565](https://github.com/Club-JDR/questmaster/commit/4007565f42e516c7acd4f9caba1cf8f56edb2db9))
* **todo:** « Sous-tâche » at a task's foot adds a subtask without unfolding it (Escape closes the field), its tour step and guide ([def49ae](https://github.com/Club-JDR/questmaster/commit/def49ae5b5848162ceb94637cd138d8ee206a8bd))
* **todo:** a subtask is reworded in place (its pencil, Enter saves, Escape cancels; PATCH /todos/&lt;id&gt;/steps/&lt;step_id&gt;/ takes done or label, the rewording not logged), its pencil and its cross shown without unfolding the task, its guide ([80cb438](https://github.com/Club-JDR/questmaster/commit/80cb438b6eadc3654cf173d6e7bb656707ccdd64))
* **todo:** the bot puts 🗒️ on a member's message as soon as it becomes a task (👀 still once someone takes it), its guides ([c886ef0](https://github.com/Club-JDR/questmaster/commit/c886ef099e642f9e2bdbf2c4026370f5e9debeb0))

## [2.1.0](https://github.com/Club-JDR/questmaster/compare/v2.0.2...v2.1.0) (2026-12-29)


### Features

* **admin:** decide by a vote on Discord with /decision ([db45fe1](https://github.com/Club-JDR/questmaster/commit/db45fe1861213513d4915cd03a2c61325ad62c63))
* **admin:** Discord channels, forums and roles picked by name in the settings, the permissions and the postable channels, read by the scheduler and never in a request; an empty channel setting says what it turns off, and each capability what it opens ([acc9102](https://github.com/Club-JDR/questmaster/commit/acc910273de9b6732d0c901ca48f3d9f0912af50))
* **admin:** sections grouped by use, current tasks first, a short admin menu in the main bar, and what waits for an admin on the dashboard and as badges, with folding groups on a phone ([9d7c6ac](https://github.com/Club-JDR/questmaster/commit/9d7c6ac517b20f41bf8acb1ff4024fbe694563a6))
* **admin:** the admins' todo, mirrored on Discord, with templates for common requests ([#268](https://github.com/Club-JDR/questmaster/issues/268)) ([e6d678e](https://github.com/Club-JDR/questmaster/commit/e6d678e95254462ced777b4a20ecba686d50ec88))
* **decisions:** asked from QuestMaster too and edited by any admin, with a minimum of votes for or against set in the admins' votes' settings and kept by each decision and project validation ([8106b59](https://github.com/Club-JDR/questmaster/commit/8106b5911824694d6097be4b2ed64ab65d5e9a7b))
* **discord:** « Accueillir » in a message's Apps menu, a form offering the presentation's author and asking the age bracket, sent as /accueillir with the same checks and reply ([98c186b](https://github.com/Club-JDR/questmaster/commit/98c186b9290a96d70e16ac960d27a4e2b2a0acb5))
* **discord:** an admin message or an article's announcement goes to any text channel of the server, by category, as the scheduler read it (the games' own left out); the admin-managed list of postable channels, its endpoints and its page are gone, its setting deleted by migration; an edited message may stay in a channel no longer offered ([b187bcd](https://github.com/Club-JDR/questmaster/commit/b187bcd005d08fd6f9f757c8721ac1e8f0637baf))
* **games:** a badge of each player's tier on the game's system on the roster (sessions played on QM: a sprout for none, a sparkle for 1 to 9, a star from 10), Ivoire icons on deep discs (two new colours in the charte, their contrast checked), the tier named for screen readers; the tooltip gives the sessions, the campaigns and one-shots without the zero counts, and the RPG experience players show on their profile (members only, `declared_experience` on the game page); the tiers' legend in the roster's footer, and its guide ([7b04691](https://github.com/Club-JDR/questmaster/commit/7b04691e8f0a8e669e6af8e699deaf20d798321c))
* **games:** optional candidate limit on games with selection, closing registrations once reached ([d2868e9](https://github.com/Club-JDR/questmaster/commit/d2868e9aae5a64e98f29b132ce346f8bff40b6ca))
* **games:** pause a campaign, and follow up the forgotten ones in the admin ([#269](https://github.com/Club-JDR/questmaster/issues/269)) ([a64666e](https://github.com/Club-JDR/questmaster/commit/a64666e9151c7f8b7f825fa18c9bbaf39f7531b2))
* **help:** a help centre at /aide/, with the club's FAQ and QuestMaster's guide, searched from the site and /aide on Discord ([0131dc6](https://github.com/Club-JDR/questmaster/commit/0131dc6a1ec2558240d42f407b1ab2887e096b3c))
* **help:** guided tours of the admin pages, the profile and the game list, listed in « Toutes les visites »; every admin page's « Aide » opens its section's article of the admins' guide, which starts with where to begin ([7230d9d](https://github.com/Club-JDR/questmaster/commit/7230d9d5f299112861181fe20463745894e9f7ef))
* **help:** three guides by role on /aide/ (FAQ, GMs', admins'), the admins' read by the admins alone and written from the app, the Discord commands of the reader's role, and the FAQ admin in tabs with bulk publishing and putting forward ([d5e7035](https://github.com/Club-JDR/questmaster/commit/d5e7035ebd8b9e38f4969aa0a354a5223a47fca2))
* **members:** ask for the GM role, or give it, with /role-mj ([dab4d6f](https://github.com/Club-JDR/questmaster/commit/dab4d6f6696cddad61e05f04e5945effcb52e6b7))
* **members:** welcome with /accueillir, and edit one's facts and settings on the profile ([eec9fb6](https://github.com/Club-JDR/questmaster/commit/eec9fb631548e4fecca7fc68c5dfeb4391c0604a))
* **moderation:** an infraction is linked to its moderation post and its task: the post picked among the forum's (the member's first, posts opened by hand included, read by the scheduler), « Sanctionner » on a task with a post fills the form, the task shows the infraction it led to, and the bot reports it in the post (severity, article, breach, admin and reason), its message edited, moved or removed with it ([61d5333](https://github.com/Club-JDR/questmaster/commit/61d53337e64d16b44e80c64a815bfce7b5a4d4d9))
* **projects,todo:** a project starts under way (no more « Idée », its status changed only by its own actions); a task's badge says only that it is done, who took it shown by its avatar; actions worded as infinitives everywhere (« Prendre », « Terminer », « Revenir à … »), the rule in the charte and checked; saved searches in a soft primary, apart from the quick ones ([d0fd5dc](https://github.com/Club-JDR/questmaster/commit/d0fd5dca0fa25aa0ad2f021b4d6cd8ac6a8bf140))
* **projects:** a project's steps are tasks of the todo, on a timeline of its deadlines under its tasks and the admins' opinion, never after its deadline (moved to it on request), a late one written in its log; its deadline is its own again, recalled in its post, counted in the statistics, and finishing it may finish its tasks; its card is shorter, its frequent actions as icons; one icon size in every button, with its rules in the charte ([e6ed49c](https://github.com/Club-JDR/questmaster/commit/e6ed49c73a081028c05e6892895866cdfdda6f89))
* **projects:** requests for the admins' opinion, a validation counted with the admins' votes' rules, a project's news shared with « Informer », « Mettre en attente » and « Reprendre », and the deadline as the milestone « Échéance » ([4dfd3e9](https://github.com/Club-JDR/questmaster/commit/4dfd3e9b2dc6faed3fff480a98c8e934e778fa59))
* **projects:** the admins' projects, each followed in a post of the projects' forum, with milestones and the bot's reminders, the admins' validations, tasks of the todo and a year's statistics ([46f90df](https://github.com/Club-JDR/questmaster/commit/46f90df3b1c8eb9699406414b8ebae23c7d12565))
* **rules:** members accept the club's rules before registering to a game and GMs the GMs' before publishing, on QuestMaster or from the rules' Discord channel; each article's sanctions table, and an infraction naming the article and breach with the sanction the table plans ([4d62459](https://github.com/Club-JDR/questmaster/commit/4d624595cac998acb1e9e286245e8ef4515d77f8))
* **rules:** the club's rules at /reglement/ on QuestMaster and club-jdr.fr, kept on Discord by the bot and searched in the help centre ([7698782](https://github.com/Club-JDR/questmaster/commit/769878270d8f4afe71a24986812ff3089789c7ec))
* **site:** article templates, the monthly news' draft and announcements on Discord ([c6625e6](https://github.com/Club-JDR/questmaster/commit/c6625e65f83eec50c71169569c2fdb95f0290272))
* **site:** donation link and association text on the public site, set in the admin settings ([549ada6](https://github.com/Club-JDR/questmaster/commit/549ada669eb98371ebc772285b91bf812252149f))
* **site:** the home page's texts are edited in the admin, with a preview (Site &gt; Accueil) ([4fb488c](https://github.com/Club-JDR/questmaster/commit/4fb488cb81d11c8aadd3209b1979f27030ac65cd))
* **systems:** a system page shows the club's activity on it (one-shots, campaigns, sessions and players over 3 months, 12 months and all time, and the last session); the statistics get a 3-month period ([e306c7e](https://github.com/Club-JDR/questmaster/commit/e306c7eeb2433335c3f6ac56d00399f05ee17cc3))
* **todo:** « Ouvrir un post de modération » on a task about a member, the bot opening a post in the moderation forum titled with the settings' prefix and the member's name, their name and Discord id in its first message, and its link on the task ([e7b6deb](https://github.com/Club-JDR/questmaster/commit/e7b6deb710541a189e7c59c9048662695a03b52f))
* **ui:** one view switch for every choice among views, the chosen one filled with the primary and placed as the heading it changes, its rules on the charte and a test refusing daisyUI tabs or hand-made switches ([ed5c3f0](https://github.com/Club-JDR/questmaster/commit/ed5c3f02969a71440f14f0789cded7b526e16b57))
* **ui:** shared shapes in every page and in the charte (CloseButton, a ghost way back, EmptyState with its section's icon, UserAvatar, text-sm banners and error lines, badges by nature, one item-card anatomy with DetailsToggle, LABEL/HINT from @shared/forms), checked by designRules.test.ts ([84cc447](https://github.com/Club-JDR/questmaster/commit/84cc447cc0c9c476cbd2855588499dfe3d539d67))


### Bug Fixes

* **front:** the game search spells every filter out; ready-made searches replace the query, the rest are filters that add up ([#262](https://github.com/Club-JDR/questmaster/issues/262)) ([80abcab](https://github.com/Club-JDR/questmaster/commit/80abcab87d62a3855c842214c99366ae9f3f9ccc))
* **games:** a game's new type moves its channel and recolors its role; an archived game's Discord tasks do nothing and its players' message is refused; the admin lists word a game's type and status in French; the archive dialog warns once, in a standing note, that it is final ([f179639](https://github.com/Club-JDR/questmaster/commit/f17963961c55f2fba1bdf47f37068b8751c91a09))
* **kudos:** a kudos message takes up to 2000 characters, a gratitude letter up to 5000 ([#260](https://github.com/Club-JDR/questmaster/issues/260)) ([7bf96d2](https://github.com/Club-JDR/questmaster/commit/7bf96d2c13d64584421f1169ca8645235a2ab4c2))
* **site:** Sonar findings on the home page editor (nested ternary, static notice, rendered-link exclusion follows its code) ([8005bf7](https://github.com/Club-JDR/questmaster/commit/8005bf7a0fb641c8a05bbf0dff9de625ad4fb9cf))
* the 2.1.0 audit's findings: inline Discord interactions answer a failure in private, a double acceptance of the rules is no error, /accueillir's task guards a missing role and a departed member, reply pictures come from public https addresses only, a game's lifecycle is refused in a view-as session, shared Discord form helpers, TODO_NO_SYSTEM worded, architecture docs completed ([ee4ee8a](https://github.com/Club-JDR/questmaster/commit/ee4ee8aea3118393be06993a3796b105b876dced))
* the 2026-12-22 audit's and SonarCloud's findings on the 2.1.0 branch ([a04c5f0](https://github.com/Club-JDR/questmaster/commit/a04c5f0db9dfa8221f4adff6b60114d6c43ca803))
* the 2026-12-28 audit's findings: a closed decision's correction adds only an admin's vote and never touches a cancelled one, its announcement words its own result; an infraction keeps its moderation post once out of the forum's copy; a game counts in a player's or GM's experience once a session was played; the GM role is given when no player role is configured; a delegate of discord.send, or an article's writer who is no admin, posts only in the delegates' channels the admins tick on « Messages Discord » (the 2.0 list kept); docs brought up to date ([7a50e8d](https://github.com/Club-JDR/questmaster/commit/7a50e8de789f97be0694d25c4b3899491c04bf15))

## [2.0.2](https://github.com/Club-JDR/questmaster/compare/v2.0.1...v2.0.2) (2026-12-13)


### Bug Fixes

* **admin:** only a draft offers deletion in the games list, and a refused one says why (INVALID_STATUS) ([#254](https://github.com/Club-JDR/questmaster/issues/254)) ([19b0ecd](https://github.com/Club-JDR/questmaster/commit/19b0ecd7d6f5f9edfe14f8e1e26d837017443a9e))
* **discord:** a report's embed puts the reporter's role by their mention instead of a lone "Signalé par: Joueur·euse" field ([#250](https://github.com/Club-JDR/questmaster/issues/250)) ([0280812](https://github.com/Club-JDR/questmaster/commit/028081291cfe11b734502ac28a287cb10e9bd544))
* **discord:** French days in Discord messages again ("Sam 19/12 - 14h00") ([#257](https://github.com/Club-JDR/questmaster/issues/257)) ([9fb29ea](https://github.com/Club-JDR/questmaster/commit/9fb29ea2ce80c9d627aac6596dbc01c1912a582f))
* **discord:** one failed-tasks alert an hour at most, quoting the latest failure ([8e7b302](https://github.com/Club-JDR/questmaster/commit/8e7b3028a8014c706ba23e5ac6a740dbef0203e5))
* **discord:** the daily access reconcile reports a game whose role was deleted on Discord instead of queuing grants that can only fail (404 Unknown Role) ([5841ce6](https://github.com/Club-JDR/questmaster/commit/5841ce6ccb7712a9300cf441f241509fd164589e))
* **front:** system fields can be searched again (game form, preferences, admin): words in any order, initials, typos, best matches first ([#249](https://github.com/Club-JDR/questmaster/issues/249)) ([e704d09](https://github.com/Club-JDR/questmaster/commit/e704d0902e15f13f3382ab67e467b9319ab6ede8))
* **front:** the hamburger menu stays within a phone's screen, and closes on a tap outside (iOS) or a followed link ([6259b8e](https://github.com/Club-JDR/questmaster/commit/6259b8ec6bdc173d457220145eebac701ffe83e9))
* **site:** /healthz, /robots.txt and /sitemap.xml answer HEAD (UptimeRobot got a 404) ([#259](https://github.com/Club-JDR/questmaster/issues/259)) ([753502b](https://github.com/Club-JDR/questmaster/commit/753502b6b7687843025d3f05f13d612b7c31a4c1))
* **site:** open games picking their players stay on the home page past their seats ("Sur sélection") ([c3e6d52](https://github.com/Club-JDR/questmaster/commit/c3e6d5226861e213634abda4c351c867fd1d57f2))
* **site:** two workers after a Redis flush agree on one page-cache version (cache.add, then read back) ([1b39088](https://github.com/Club-JDR/questmaster/commit/1b39088f0d5fb1b7a48d5279d9cd7f481b0d1479))
* **trophies:** a revoke that fails in the database is rolled back, so the game's commit still goes through ([97c1965](https://github.com/Club-JDR/questmaster/commit/97c196540e0006a84f45a54054a923b07e91bd97))
* **view-as:** a game page's report and the GM's message to the players are refused while viewing as a member (VIEWING_AS) ([b9d6203](https://github.com/Club-JDR/questmaster/commit/b9d6203476831b51e06e2564b13a47d98e21240b))


### Documentation

* ShowcaseService, next sessions per game, the failed-tasks alert throttle, the date helpers, the « Adhérez » text and the site's page cache ([82b6d65](https://github.com/Club-JDR/questmaster/commit/82b6d654461d47bc5e0a73711689949b6565ae9c))

## [2.0.1](https://github.com/Club-JDR/questmaster/compare/v2.0.0...v2.0.1) (2026-12-10)


### Bug Fixes

* **discord:** only an Unknown Member/User 404 means a member left; an Unknown Guild (wrong server id, bot removed) no longer marks everyone inactive nor refuses their writes ([f3a5cbe](https://github.com/Club-JDR/questmaster/commit/f3a5cbea176bddf217a9c530316de61a60761af1))
* **front:** the header's controls no longer slide over the QuestMaster wordmark on phones (tighter gaps below 448px, « Connexion » label, logo only below 360px) ([92827af](https://github.com/Club-JDR/questmaster/commit/92827afe532f6f19756ef6447f957774c60275ba))
* **site:** home shows open games full width, then next sessions (one per game) beside the news, five of each ([e4dba17](https://github.com/Club-JDR/questmaster/commit/e4dba1782c56f9c09dafbbd3c46da18ef0c3b580))
* **site:** open games leave out full ones and show their cover, format and seats on their own lines; next sessions as a compact agenda (eight) with a link to the calendar; room before the footer ([d563c17](https://github.com/Club-JDR/questmaster/commit/d563c17e45c35df22f2e1c0199f75e359fb47904))
* **site:** public reads keyed by their path, so the browser reuses the rendered data instead of fetching it again (an error page over a cached page when the API was down) ([7dddb01](https://github.com/Club-JDR/questmaster/commit/7dddb01d6c3833a2b9228e258e051a431ec36349))

## 2.0.0 (2026-12-05)


### ⚠ BREAKING CHANGES

* **auth:** POST /api/v1/auth/token/ is gone.
* the questmaster image serves no page: deploy questmaster-front and point the proxy at it. The compose service app is now back (app-test is back-test); db and redis are no longer published on the host. Register the API Discord callback and drop DISCORD_REDIRECT_URI. Members log in again once.
* **site:** public site on Nuxt (front/vitrine/), Node 26, Flask vitrine removed
* the Flask app is now `qm` (`flask --app qm`, `FLASK_APP=qm`) and the WSGI entry point is `wsgi_qm:app`. Local `.env` files setting `FLASK_APP=website` must be updated.
* `website.{models,repositories,services,client, exceptions,logging_config,extensions,bot,permissions,utils}` moved to `core.*`; `website.utils.assets` and `website.utils.markdown` moved to `core.web.*`.

### Features

* a link to the club's site in the menu ([78f15e2](https://github.com/Club-JDR/questmaster/commit/78f15e274d5abbe8c834d48f1deb8751bc8fd4b1))
* a refused login names the Discord account and links the invite ([f2648c3](https://github.com/Club-JDR/questmaster/commit/f2648c343628a309870b30dd09c401e078afbcd7))
* **a11y:** WCAG 2.2 AA pass over the public UI ([9cc2615](https://github.com/Club-JDR/questmaster/commit/9cc2615f68382322fb739a838a0c793a2142da05))
* **add-session:** Pre-fill add-session modal based on game frequency, fall back to game date if future, else today at game hour ([c67ab69](https://github.com/Club-JDR/questmaster/commit/c67ab693eeb7bd406985c016e6ac60e8132990db))
* **admin:** add cache-clearing CLI command and admin settings panel ([d199cee](https://github.com/Club-JDR/questmaster/commit/d199cee6d98fee41cdf7523d5b53bd65c02fe069))
* **admin:** add granular permissions (RBAC) for delegated admin access ([c799d3a](https://github.com/Club-JDR/questmaster/commit/c799d3a2c8bc6bf386bdc714bc8695660f88a3b5))
* **admin:** add one-click trophy increment/decrement ([ce54c34](https://github.com/Club-JDR/questmaster/commit/ce54c3499b9ea12cdd5a92feffeb991e1732691e))
* **admin:** add search and pagination to admin list views ([01ba5b9](https://github.com/Club-JDR/questmaster/commit/01ba5b94f70be858b5d2670fe2b864c141ce220b))
* **admin:** editing a member needs users.manage ([712f3c1](https://github.com/Club-JDR/questmaster/commit/712f3c1358204b5cf781fee2eea7249dfbed54c8))
* **admin:** expose all user actions on the user edit page ([2e6feac](https://github.com/Club-JDR/questmaster/commit/2e6feac958b6f176a45d730521ec60858ff1b0f5))
* **admin:** group admin sections by domain ([28c07f8](https://github.com/Club-JDR/questmaster/commit/28c07f8c57e2454f1240b555aa02cb75250810bb))
* **admin:** let a superuser admin view-as another user ([e8f1757](https://github.com/Club-JDR/questmaster/commit/e8f175748aaf346bc188a5cbe9ecd16266d34603))
* **admin:** let an admin manually award or revoke trophies for an archived game ([b983480](https://github.com/Club-JDR/questmaster/commit/b9834806c25509b03b0b6feffa7fa34c026de028))
* **admin:** link GM name in games list to user games page ([ec64858](https://github.com/Club-JDR/questmaster/commit/ec6485827e62026a1fd28d43e3218b7f83579778))
* **admin:** list games for a specific special event ([d2b7877](https://github.com/Club-JDR/questmaster/commit/d2b7877e4bb526cb8d647c4e5911075ea41e9327))
* **admin:** list games per user (as GM and as player) ([efe457f](https://github.com/Club-JDR/questmaster/commit/efe457fc3dcb33064ca876f3636bef7a3fe36838))
* **admin:** manage messages and channels in admin ([8b58285](https://github.com/Club-JDR/questmaster/commit/8b58285edee56c728c4bd01ad9b5d8dfea486a28))
* **admin:** manage user trophies from the user page ([5c19a4e](https://github.com/Club-JDR/questmaster/commit/5c19a4e29e67c7c3116ae9135493956ef2b77219))
* **admin:** replace Flask-Admin with custom DaisyUI admin blueprint ([bbdb981](https://github.com/Club-JDR/questmaster/commit/bbdb981d774e1120e651a9b70b1421830b4b9ff3))
* **admin:** smart-search filters on every admin list ([e6136de](https://github.com/Club-JDR/questmaster/commit/e6136de04cbdc8b43a882e78f830bc55292a5793))
* **api:** add game CRUD endpoints with Marshmallow validation ([b02a36e](https://github.com/Club-JDR/questmaster/commit/b02a36e35b77a2e694913b9c51331a35bce5a10f))
* **api:** admin endpoints for Discord categories and outbox, users, audit and the games editor ([f743427](https://github.com/Club-JDR/questmaster/commit/f743427ee2e1143e37aa3b14b64917fdc93fe093))
* **api:** admin endpoints for reference data, trophies, moderation, Discord messages, settings and permissions ([06a6472](https://github.com/Club-JDR/questmaster/commit/06a64724a8503ac9f8c653a9408a59af53a58690))
* **api:** anonymous read-only public site API (/api/v1/public/) ([81f109c](https://github.com/Club-JDR/questmaster/commit/81f109c357e1caebc7ce8e624e5b086405e3e1e4))
* **api:** filter the game lists by GM name, day, time of day, weekday and frequency ([5a722f2](https://github.com/Club-JDR/questmaster/commit/5a722f240ad0d5dcdc6076d96cfbe3a45ff68a6a))
* **api:** refresh-cookie auth, lifecycle/registration/session endpoints, API test & doc guards ([711337a](https://github.com/Club-JDR/questmaster/commit/711337ad41e553b240d99f9c3b54f22657ab9159))
* **api:** site CMS and media library endpoints, completing the admin API ([638f7c1](https://github.com/Club-JDR/questmaster/commit/638f7c1014a6f7ee183e88d5fe94bdb45f6671b4))
* **auth:** admin view-as on the front's API sessions ([e21541e](https://github.com/Club-JDR/questmaster/commit/e21541e974eb7312bc818ee9a8dadb28960a0c08))
* **badges:** add per-event leaderboard tab to the badge classement page ([f9f4662](https://github.com/Club-JDR/questmaster/commit/f9f4662d559e23587a10d7ef51876c3ab5373319))
* **brand:** denser light glass, base-300 veil and shared radii ([12d4e4c](https://github.com/Club-JDR/questmaster/commit/12d4e4c933b2721e52b69d3f09e9575edd70cda5))
* **brand:** share brand images between apps and use the round logo favicon ([b2908be](https://github.com/Club-JDR/questmaster/commit/b2908be2f7d392fcfda96212ffefc1bdf83af0da))
* bundle FullCalendar via npm instead of CDN ([0e57b23](https://github.com/Club-JDR/questmaster/commit/0e57b2368406a8222931e81b48b13acd1977fbd9))
* **channels:** reconcile, create, and auto-provision Discord categories ([fe27c60](https://github.com/Club-JDR/questmaster/commit/fe27c6060d5da5c43bc0299473bc9ea696d0c5ce))
* **ci:** skip lint and tests when only docs, templates or workflows change ([71e13b3](https://github.com/Club-JDR/questmaster/commit/71e13b3d20b5404b09655276c716faba70165de8))
* **config:** allow DB overrides for operational Discord settings ([af56068](https://github.com/Club-JDR/questmaster/commit/af560687c7addcbb3042ffc1ee764aa1e627e725))
* cut-over to separate containers (static front, API-only back), Jinja UI retired ([93fe3b4](https://github.com/Club-JDR/questmaster/commit/93fe3b4ce321ab71246275588c3a44961736dfb0))
* **dashboard:** agenda-first personalised landing dashboard ([24af753](https://github.com/Club-JDR/questmaster/commit/24af753149dc911410c19a051e3ed83e223adf38))
* **deploy:** a maintenance page on the host proxy while QuestMaster is down ([4efab0a](https://github.com/Club-JDR/questmaster/commit/4efab0a70fa94a99070efac86714a932f8014a42))
* **deploy:** deploy.sh checks .env against env.spec, saves the database, deploys a tag and rolls back ([bb3879b](https://github.com/Club-JDR/questmaster/commit/bb3879bed195a9c064dadc4bfaf3a2c02d36ff73))
* **deploy:** hourly backups of the database and media to restic ([6a3fb7c](https://github.com/Club-JDR/questmaster/commit/6a3fb7cad80effc355730d8f4a0447450a09e584))
* **deploy:** HSTS on both host vhosts, a day to start with ([afe90e7](https://github.com/Club-JDR/questmaster/commit/afe90e776d901c33bd4f3e88b2409ca40ebb6faf))
* **deploy:** the public site gets its own maintenance page ([b158f8e](https://github.com/Club-JDR/questmaster/commit/b158f8e034bf6ba06fd33ae01b96059897f190cb))
* **design-system:** frosted surfaces in both themes, as tokens with a build check ([cc69def](https://github.com/Club-JDR/questmaster/commit/cc69def26b6c9a61e9d5210057bb56ce7261aae8))
* **discord:** /avertir and /infractions moderation slash commands ([d97e8c7](https://github.com/Club-JDR/questmaster/commit/d97e8c7f0bdca9f77bf62e3df7db29e2f2de0010))
* **discord:** /signaler takes the report's reason, person and session, through the same service as the page ([8c1d842](https://github.com/Club-JDR/questmaster/commit/8c1d8423043c52bb6639e038f48334597ad5b700))
* **discord:** add direct channel permissions mode and GM notify button ([579bbdf](https://github.com/Club-JDR/questmaster/commit/579bbdfec7647fdf07855189e0d76ef0fd735744))
* **discord:** alert the admins' channel when a task is dead-lettered ([9dd7350](https://github.com/Club-JDR/questmaster/commit/9dd7350bc89ecfc106b960fd196876ca4b07bd2e))
* **discord:** asynchronous, checkpointed publish through the outbox (phase B) ([fcef2b7](https://github.com/Club-JDR/questmaster/commit/fcef2b76761c9f8ae3e39f3eecf4fe3ebe063fc7))
* **discord:** mention scheduling sessions in advance in the initial channel message ([8875847](https://github.com/Club-JDR/questmaster/commit/8875847ec41c46b650bec06e10eeb6013cb4143f))
* **discord:** multi-embed messages with link buttons ([8bfb3f7](https://github.com/Club-JDR/questmaster/commit/8bfb3f7194f3cae1815883af23f6b27bbcfac9cf))
* **discord:** sidekick bot to run QuestMaster actions via slash commands ([0cdaea3](https://github.com/Club-JDR/questmaster/commit/0cdaea3be69b20c8bda747d3395dfbea00e909a6))
* **discord:** transactional outbox for state-pushing Discord calls (phase A) ([e3796eb](https://github.com/Club-JDR/questmaster/commit/e3796ebd628f8303a5f02f8fab5adcf518ec5081))
* **front:** a session ending mid-visit is noticed, in every tab ([255a7d7](https://github.com/Club-JDR/questmaster/commit/255a7d755456c5fa741125b70976230ee48bc6b1))
* **front:** error pages in the club's tone (404, 403, failure, new version, offline) ([3352316](https://github.com/Club-JDR/questmaster/commit/335231677741b06e6f8661880877b85ab46b0df2))
* **front:** forms ask before losing unsaved changes ([4dda133](https://github.com/Club-JDR/questmaster/commit/4dda133de8919da3d541e1a99dc545599b4aceea))
* **front:** guided tours of the real pages, suggested on a first visit ([6bf7e20](https://github.com/Club-JDR/questmaster/commit/6bf7e2033ccd68cb2956a349f37226b094480c1f))
* **front:** loading skeletons that match their page ([b8514b9](https://github.com/Club-JDR/questmaster/commit/b8514b97d512dde73c8f55b38c36f7edade4aede))
* **front:** log failures that are not API answers ([d3ebe89](https://github.com/Club-JDR/questmaster/commit/d3ebe891a341f5226bc98784720852d069f486ad))
* **front:** offer to reload when a piece of the app is gone (new version online) ([c314cd2](https://github.com/Club-JDR/questmaster/commit/c314cd266f9ffb50f1645c42384cfbc9f7e5fae4))
* **front:** pages refresh when going back to the tab, polling can be stopped ([aa452a2](https://github.com/Club-JDR/questmaster/commit/aa452a2b51a1934b61353cc2101e80eb8a17bd32))
* **front:** players are added and removed in the players card ([b238115](https://github.com/Club-JDR/questmaster/commit/b23811557f60ceb1a4cd2421304cffcfd641b118))
* **front:** port the Konami code easter egg to the Vue front ([f50786e](https://github.com/Club-JDR/questmaster/commit/f50786e755ec859313c9cd5e26959e58f57c78ab))
* **front:** security headers, only the calendar widget may be framed ([ef3cde9](https://github.com/Club-JDR/questmaster/commit/ef3cde9442f7081d52db4f61a07dc64e1e23b1c6))
* **front:** serve the admin dashboard and the reference data (systems, VTTs, events) from the Vue front ([b7e6ad4](https://github.com/Club-JDR/questmaster/commit/b7e6ad4c89ee70179e76ef28cf63cf00c864114e))
* **front:** serve the application logs from the Vue front ([7cc94eb](https://github.com/Club-JDR/questmaster/commit/7cc94eb3afda4e9097fea0aea69d573e63a8efaf))
* **front:** serve the badge admin (definitions and a user's badges) from the Vue front ([b2fe5bd](https://github.com/Club-JDR/questmaster/commit/b2fe5bd44fa21f6a219f8275a3f7bea875ee38c1))
* **front:** serve the badge leaderboard from the Vue front, with a Playwright E2E harness ([46fd7c3](https://github.com/Club-JDR/questmaster/commit/46fd7c33781a7e679847c742a58c12b36113e18f))
* **front:** serve the charte from the Vue front and retire the Jinja admin ([973f8a6](https://github.com/Club-JDR/questmaster/commit/973f8a6234bd31e94a5460cfd793121a4c815266))
* **front:** serve the dashboard from the Vue front, with its open-games and agenda/stats endpoints ([a560788](https://github.com/Club-JDR/questmaster/commit/a5607889edd4ae285facc9c0825980b35b6da9a2))
* **front:** serve the Discord categories admin from the Vue front ([14c494b](https://github.com/Club-JDR/questmaster/commit/14c494b5504feb9519afbbfb4cee7c2e0f40a518))
* **front:** serve the Discord commands help from the Vue front ([99da42e](https://github.com/Club-JDR/questmaster/commit/99da42e884a6f45f21340bdadd22eaf021775840))
* **front:** serve the Discord messages admin from the Vue front ([7923832](https://github.com/Club-JDR/questmaster/commit/7923832e4c158e93f1283f9324ce9f2162b129e2))
* **front:** serve the Discord outbox tasks from the Vue front ([3dc00e2](https://github.com/Club-JDR/questmaster/commit/3dc00e272a423299d54c762cb21e422335fb2f41))
* **front:** serve the game form (new, edit, clone, branch) and the preferences from the Vue front ([adfefe7](https://github.com/Club-JDR/questmaster/commit/adfefe7a7bb4dcfc524bbb90aee85406623bc9b1))
* **front:** serve the game lists (search, event, Mes annonces, Mes parties) from the Vue front ([2d575d5](https://github.com/Club-JDR/questmaster/commit/2d575d58c10f80fe2baea51c4f9cb545525526a4))
* **front:** serve the game page from the Vue front, with its public read model and the report, notify and carry-over endpoints ([c3f364a](https://github.com/Club-JDR/questmaster/commit/c3f364a55aee13286cdac36866b675c8a7c11b9c))
* **front:** serve the games' audit trail from the Vue front ([7da4ea8](https://github.com/Club-JDR/questmaster/commit/7da4ea89bff9b00f25dd6ee9b1109fe4d6f41cff))
* **front:** serve the Informations pages (badges, calendar, stats, systems, VTTs) from the Vue front ([a61d119](https://github.com/Club-JDR/questmaster/commit/a61d119acac9e78c52c83d55cd820dd1f2e8760e))
* **front:** serve the media library from the Vue front ([d5b0930](https://github.com/Club-JDR/questmaster/commit/d5b09305fc95b0c1455248b087398715662a8e9f))
* **front:** serve the moderation admin from the Vue front ([dc948bc](https://github.com/Club-JDR/questmaster/commit/dc948bc33a3ca4938295b27eb85001d41832bc74))
* **front:** serve the permissions admin from the Vue front ([f967a6b](https://github.com/Club-JDR/questmaster/commit/f967a6baabd4ada8076e038d1e66edb4a637c30a))
* **front:** serve the raw games editor from the Vue front ([114cb48](https://github.com/Club-JDR/questmaster/commit/114cb48e9cff2200f788b74e9b4487017f648e3d))
* **front:** serve the settings admin from the Vue front ([2b75673](https://github.com/Club-JDR/questmaster/commit/2b756739e610a4127f2f9e922ef0aa296a9cabe2))
* **front:** serve the site's pages, articles and redirections from the Vue front ([cab4485](https://github.com/Club-JDR/questmaster/commit/cab4485d8b4d8cfe27e8503b2e5c08a4b385ed6f))
* **front:** serve the users admin from the Vue front ([6a94336](https://github.com/Club-JDR/questmaster/commit/6a943365d574a4f13a16d34b06ac2267a0fb182c))
* **front:** the game page is managed and edited in place ([69d6e71](https://github.com/Club-JDR/questmaster/commit/69d6e717d3d53a71048e6e60104b31f225e60e04))
* **front:** the logs and Discord tasks pages refresh themselves ([16bfd66](https://github.com/Club-JDR/questmaster/commit/16bfd660e7c39a6e8c84b6a962fefd39f0de6162))
* **front:** unexpected errors are logged and told to the visitor ([afc14bd](https://github.com/Club-JDR/questmaster/commit/afc14bd3874b1bfdf2ec1c9f58d8b668b229bebd))
* game pages load ahead on hover or focus ([3adcc0c](https://github.com/Club-JDR/questmaster/commit/3adcc0c2b903d605c6f4519de4c04adb744b3113))
* **game-details:** add session count warnings in archive modal ([c5dc7aa](https://github.com/Club-JDR/questmaster/commit/c5dc7aa0c6064ad44db9c7eab2a8ce3626a96892))
* **game-details:** add session nudge for GMs on in-progress campaigns ([90709bf](https://github.com/Club-JDR/questmaster/commit/90709bf0a2ec089af4cab81b0ca6da5bbebe180e))
* **game-form:** pre-fill date to today 20:30 ([5a4c6cd](https://github.com/Club-JDR/questmaster/commit/5a4c6cd98b8ce39043ba7d352e8cd842aca63473))
* **game:** archiving says no badge goes to a game without sessions ([6395af5](https://github.com/Club-JDR/questmaster/commit/6395af5cb8e1a52f5c3d4b50749cfd91980bd0c6))
* **games:** add a placeholder for additional info in the game form ([8c13c9d](https://github.com/Club-JDR/questmaster/commit/8c13c9d864d8bbff0883ff7766968f45fae740d5))
* **games:** add open-to-viewers flag with spectator follow + agenda ([9334ec7](https://github.com/Club-JDR/questmaster/commit/9334ec7fb99ff73ab016944217547191b66bdc10))
* **games:** allow switching a published game between one-shot and campaign ([d090817](https://github.com/Club-JDR/questmaster/commit/d0908176cc80f9f56f9d78e73754742ba9f330a4))
* **games:** block self-registration on a schedule conflict ([baf15fb](https://github.com/Club-JDR/questmaster/commit/baf15fbfa2938b4711ddd256822f9ca5df5bc4b0))
* **games:** let a GM branch a campaign into a quick replacement one-shot ([81cff83](https://github.com/Club-JDR/questmaster/commit/81cff8364ccb658c1783fcf91bb9933c0ba6543b))
* **games:** normalise imgur page URLs to direct image links on the game form ([444976c](https://github.com/Club-JDR/questmaster/commit/444976ca5f311ee16ca65409cbcaedf0ca72dcc8))
* **games:** one game list, header quick search and saved searches ([a53f9e2](https://github.com/Club-JDR/questmaster/commit/a53f9e27d1c1aa436f04b946f657ca547c5fa937))
* **games:** per-user defaults for the game creation form ([7e53aa9](https://github.com/Club-JDR/questmaster/commit/7e53aa9a292a05dae248abed94a539aa5a120b99))
* **games:** persist whether trophies were awarded on archive ([dfe55f4](https://github.com/Club-JDR/questmaster/commit/dfe55f45663d0976a8b1c279b6769f59c395ed78))
* **games:** render description/complement as sanitized Markdown ([1599a4f](https://github.com/Club-JDR/questmaster/commit/1599a4fb0e6c570b19b608208bfd4631a701b20d))
* **games:** report templates, the person and session concerned, and a preview before sending ([49995e5](https://github.com/Club-JDR/questmaster/commit/49995e55f85308010b08f913d76df059aa5618eb))
* **games:** show a user's system experience on their avatar tooltip ([3b14c34](https://github.com/Club-JDR/questmaster/commit/3b14c341a2d3f8165bc8e1b0dea98def27c6aea8))
* **games:** show the year in the session list of the game details ([76d6a00](https://github.com/Club-JDR/questmaster/commit/76d6a001421d6378e1f4638b0fc542b033d31cad))
* GMs retry a failed Discord setup ([d82661c](https://github.com/Club-JDR/questmaster/commit/d82661cca68a764c7774f933cda95e2f9bed3f58))
* going back keeps the scroll position ([237795b](https://github.com/Club-JDR/questmaster/commit/237795bb7a4d63f93d2368391f19d0b0dd61bed1))
* **gratitude:** gratitude letter campaigns (Christmas, Valentine's Day), moderated and delivered all at once; Markdown and Giphy/Tenor GIFs in letters and kudos ([1554f61](https://github.com/Club-JDR/questmaster/commit/1554f61b39574d52739d6094f3a2bbf48f47e640))
* **health:** scheduler heartbeat, watched on /api/v1/health/scheduler/ ([af7b542](https://github.com/Club-JDR/questmaster/commit/af7b542dc0ddacea73adab4db19643583f49cc26))
* infractions outlive the account, under its Discord id ([638debe](https://github.com/Club-JDR/questmaster/commit/638debed679e4e9292d1597e701b9e8cafa333d9))
* **kudos:** private kudos, received and sent tabs, sorted by date, game or member ([9acd030](https://github.com/Club-JDR/questmaster/commit/9acd030bb09ca607519b72c9282587e0c1ae23f3))
* **live:** game pages, lists and dashboard follow changes as they happen (server-sent events) ([602ce4c](https://github.com/Club-JDR/questmaster/commit/602ce4cc8e21aea83ef50ff8c43217f455f05074))
* **logging:** persist app logs with admin browsing page ([#188](https://github.com/Club-JDR/questmaster/issues/188)) ([2ec706d](https://github.com/Club-JDR/questmaster/commit/2ec706da3712a38d178db1b5b87f402785a46464))
* members inactive for three years are deleted, or on request ([4ef7dbe](https://github.com/Club-JDR/questmaster/commit/4ef7dbe3a0da36e464f4709b751955967b7c15f9))
* **memberships:** join the club with HelloAsso ([2d49e9c](https://github.com/Club-JDR/questmaster/commit/2d49e9caa24f35cf24deb51d6cb28dca1b9693a2))
* **memberships:** season end, refunds, identity retention, manual entries and corrections, E2E with a fake HelloAsso ([6125bff](https://github.com/Club-JDR/questmaster/commit/6125bff93ad24c676d2d2e9cd2f0f0cf6eb78b43))
* **mobile:** carousel dots and swipe hint on cards pages ([be56e5e](https://github.com/Club-JDR/questmaster/commit/be56e5ec72612ce705de101b8b1426f6bb27e07c))
* **mobile:** swipe carousel for game cards ([29fd148](https://github.com/Club-JDR/questmaster/commit/29fd1485e9845ac3a86cf676ce1a435666e88dd9))
* **moderation:** add a "Note" level below reminders for non-infraction context ([8cf7ea0](https://github.com/Club-JDR/questmaster/commit/8cf7ea072880252f50d314127529575b33234306))
* **moderation:** filter the infractions list by severity ([f359aeb](https://github.com/Club-JDR/questmaster/commit/f359aebca38c1bd40b8259efe12b2c3b65d0c43b))
* **moderation:** in-app infractions to replace Mee6 !warn / !infractions ([39fdcf5](https://github.com/Club-JDR/questmaster/commit/39fdcf56b47540d7674f5f0573d31cbe1df267fc))
* pages load behind skeletons ([7a3045d](https://github.com/Club-JDR/questmaster/commit/7a3045dabded0d85326fd43fe189777cbf3ebdd7))
* pages reopen from a short-lived cache ([fa11ab8](https://github.com/Club-JDR/questmaster/commit/fa11ab89a9411f81216099f95a9e4cd314d651c8))
* **preferences:** player preferences, saved-search management and a side menu ([eb7faaf](https://github.com/Club-JDR/questmaster/commit/eb7faaf594e51165eaef922fd4b579aebbdea28b))
* **profiles:** member profiles and kudos, replacing the badges page ([37392c7](https://github.com/Club-JDR/questmaster/commit/37392c7588a345dda302e52f20a353dd7cbbfa26))
* rate limits on logins, reports and notifications ([8ad011d](https://github.com/Club-JDR/questmaster/commit/8ad011d05aee0e6186bbf51b6e782391fd1919c6))
* record when members were last active ([3ef773a](https://github.com/Club-JDR/questmaster/commit/3ef773ae984617565185486f62be75867c626a89))
* remove calendar intermediate modal, open picker directly on button click ([a9f1e89](https://github.com/Club-JDR/questmaster/commit/a9f1e89d02f919c2887d0c263979408877e9ad57))
* **search:** one smart search field for every list ([419c222](https://github.com/Club-JDR/questmaster/commit/419c2222c88d184fbf59f86cab576452018f4ec8))
* **sessions:** send a Discord reminder 24h before a scheduled session ([05d292d](https://github.com/Club-JDR/questmaster/commit/05d292db84713c7255b4fe7dc5c37de89c813265))
* **settings:** make card-grid page size admin-configurable ([0da1eaa](https://github.com/Club-JDR/questmaster/commit/0da1eaab13e13db94e6d7ebefd8198108a718cc0))
* sign-up and follow show at once ([0a04280](https://github.com/Club-JDR/questmaster/commit/0a042809c564f7da4d2eee92156428538ba1e589))
* **site:** « Adhérer » goes to the open membership, and the key figures count the members ([659d748](https://github.com/Club-JDR/questmaster/commit/659d748d422cb07b771b00254c2455d08c89c64e))
* **site:** add content models and migration for the public site ([d7e9e54](https://github.com/Club-JDR/questmaster/commit/d7e9e54a5edcded0358a6d1b15650a06e8cfd95a))
* **site:** add sub-pages under a parent page ([b08876d](https://github.com/Club-JDR/questmaster/commit/b08876d3ff5d58e238e6aa18a41f062a1ec2fdf9))
* **site:** add the Club JDR public site app with its own Docker image ([f5d0a25](https://github.com/Club-JDR/questmaster/commit/f5d0a2522a261b22e564c0e2c8d8edf2892f540e))
* **site:** add the CMS admin, media library and live SEO score ([8aed40c](https://github.com/Club-JDR/questmaster/commit/8aed40c9c12cd7653b6117c2ce57e40539882749))
* **site:** an address into a folded block opens it (old Appel de Cthulhu sub-pages) ([470a385](https://github.com/Club-JDR/questmaster/commit/470a3853a3e233f04a9d3aa6d045e17a5b994664))
* **site:** configurable Discord invite, replacing the server widget ([9191db7](https://github.com/Club-JDR/questmaster/commit/9191db745e56791019e17adb8b326b65c9cf4ff9))
* **site:** credit Melchior Ascaride for the logo and illustration ([ba7749e](https://github.com/Club-JDR/questmaster/commit/ba7749ec938a3e9e13388bab9805eb78ad541f98))
* **site:** GA4 behind a CNIL consent banner ([739f73c](https://github.com/Club-JDR/questmaster/commit/739f73c6c73dd8a2b5e592b8b0f37e707d12815c))
* **site:** legal pages and contact address in the footer ([0f10892](https://github.com/Club-JDR/questmaster/commit/0f1089224bb6f943d91691a2522ddcbf0b049fc8))
* **site:** link QuestMaster in the menu and present it on the home page ([4a2a1f7](https://github.com/Club-JDR/questmaster/commit/4a2a1f7c604ea9d224c13903bdcf3a15d9118c33))
* **site:** public site on Nuxt (front/vitrine/), Node 26, Flask vitrine removed ([e26b7d3](https://github.com/Club-JDR/questmaster/commit/e26b7d329b2bc0e396f690df05ac1cae912697e5))
* **site:** richer page content, table of contents and sub-menus ([bb7f64c](https://github.com/Club-JDR/questmaster/commit/bb7f64cecaa587e116845add8969d2bf80b6fa1a))
* **site:** SEO duplicate check, redirect hits, Lighthouse audit and running events on the homepage ([5cfa420](https://github.com/Club-JDR/questmaster/commit/5cfa420c5cdf2659a345d30441789f8f86364005))
* **site:** show Discord player and GM counts instead of members ([020d78d](https://github.com/Club-JDR/questmaster/commit/020d78d19f59aea9ed5dd638335e5e707f2dc668))
* **site:** show games organised and lead the home page with the club ([4ee58e6](https://github.com/Club-JDR/questmaster/commit/4ee58e61039059f95c08740da42ef6247b3f3626))
* **site:** show sub-page preview cards on parent pages ([e58cd0c](https://github.com/Club-JDR/questmaster/commit/e58cd0cd489aa09f2b3eef6ca22445d72da2bc37))
* **site:** the home page's « Adhérez » text is written per tier in the admin, and the site drops its cached pages within seconds of a change ([2f3f2e9](https://github.com/Club-JDR/questmaster/commit/2f3f2e9239094ca1b7cb05865200da20467bbcdc))
* **site:** the news list comes 12 articles a page ([9ca85f1](https://github.com/Club-JDR/questmaster/commit/9ca85f1de4a9af7e1038b3457696d85f79e9f720))
* **stats:** app-wide overview on the statistics page ([f6ab7a0](https://github.com/Club-JDR/questmaster/commit/f6ab7a00dc3fcec57edeb8485d7ab64c476908f4))
* **stats:** period filter (Mois / Année / Depuis le début) for the stats pages ([7de7ec1](https://github.com/Club-JDR/questmaster/commit/7de7ec1fb0432556124587f074db2bcabe24989d))
* **stats:** split monthly activity by game type ([7bdc57b](https://github.com/Club-JDR/questmaster/commit/7bdc57b1ba16296dbf6686204bca2bbfea8b65ef))
* **stats:** the club's relationship graph (/stats/reseau/) ([05221fb](https://github.com/Club-JDR/questmaster/commit/05221fb5543a8ea5432d723d89833349f9db4e7e))
* **system:** a system's page shows its open games, linked to the full search ([4e02fab](https://github.com/Club-JDR/questmaster/commit/4e02faba10da293a5f30b647a92f3b2b7b2f91f3))
* **systems:** add public system pages with lightweight matchmaking ([84c66e0](https://github.com/Club-JDR/questmaster/commit/84c66e08550ee80356c1cf4e6847abd619185aa2))
* the first session follows the announcement's new date ([4d1b913](https://github.com/Club-JDR/questmaster/commit/4d1b913fe9cb2f2e8c01ba9da0c2433c7099deb2))
* the game form keeps an unsaved draft ([0edd5cc](https://github.com/Club-JDR/questmaster/commit/0edd5ccaa52b4d41d7728b9ba7e31488c9f7548f))
* the game page says what happened where you are ([5a72c00](https://github.com/Club-JDR/questmaster/commit/5a72c00d995e734cc6fdbd20408f42b7c32dcca5))
* typed session durations, renamed games follow on Discord ([259aca3](https://github.com/Club-JDR/questmaster/commit/259aca3a0d9c69055a6d88611f6b01b7e69420a9))
* **ui:** add image URL validation with error feedback in game form ([3ba7542](https://github.com/Club-JDR/questmaster/commit/3ba75425ba70bd583cb08630620b110ab4af93ef))
* **ui:** add the Club JDR design system and share it with the public site ([75e75f4](https://github.com/Club-JDR/questmaster/commit/75e75f45816f97590d16c55cd7f993fd289cb797))
* **ui:** display sessions in reverse chronological order on game details page ([91fd9cb](https://github.com/Club-JDR/questmaster/commit/91fd9cb15eaefd359a37180725ef6d7c4ca24dbf))
* **ui:** frost light-theme surfaces over the page backdrop ([2e77378](https://github.com/Club-JDR/questmaster/commit/2e773789685425b9c1a6cf282f8242112747dd9b))
* **ui:** liquid glass surfaces, centre dice and a glass edit bar ([176f9f7](https://github.com/Club-JDR/questmaster/commit/176f9f74ffe96927138f7d4bddda19ae8a2bf086))
* **ui:** replace Konami page flip with random illustration effects ([cef6509](https://github.com/Club-JDR/questmaster/commit/cef65095d08cb8e33c2b02ca8ab906ccaf269c50))
* **ui:** restyle QuestMaster with the club brand ([5ef01f3](https://github.com/Club-JDR/questmaster/commit/5ef01f3f4144ebdef6179ade291b0eb6f03cc68b))
* **ui:** show latest session date on game card when more recent than game date ([26b8b2d](https://github.com/Club-JDR/questmaster/commit/26b8b2dbb0d4fe19cd1ac68f249523622f4722c8))
* **ui:** show next upcoming session date on game card, falling back to most recent past or game date ([f7c187f](https://github.com/Club-JDR/questmaster/commit/f7c187f0d6d7cfcde2acc83244afd7eebc234605))
* **ui:** smooth card refresh with skeleton loading state ([5a6b92e](https://github.com/Club-JDR/questmaster/commit/5a6b92ef6bb9aa82ccd90cce8443e84053a109c5))
* **ui:** smooth fade transition on game card refresh ([dcacdc1](https://github.com/Club-JDR/questmaster/commit/dcacdc1dc939b455d77424348af4eb405b130310))
* **ui:** type-based card border color + status ribbon for non-open games ([bb284ec](https://github.com/Club-JDR/questmaster/commit/bb284ec8b40e5ebe0e01547f0a8119ac15a5ae27))
* **ui:** warm up the theme with the club palette and a dice backdrop ([5f2539e](https://github.com/Club-JDR/questmaster/commit/5f2539e667072d51619f72021829bf854cbd83c6))
* update introjs to new daisyui ([42ef826](https://github.com/Club-JDR/questmaster/commit/42ef826f3f83ef7ecc1225a35f591b41e8656b92))
* **users:** add and search users by Discord username ([c11fb22](https://github.com/Club-JDR/questmaster/commit/c11fb224857356d90e1b4ca84df2e0ef6c07ca81))
* **users:** let admins block a GM from posting games ([1af7c93](https://github.com/Club-JDR/questmaster/commit/1af7c93a523b71ece9331e0b3e623fbe882b9b6c))


### Bug Fixes

* a VTT used by games cannot be deleted ([504f3bd](https://github.com/Club-JDR/questmaster/commit/504f3bddca9247cef8095ed2f0cc10fe6c7e3da2))
* add explicit HTTP methods to demo routes ([4b9fcbf](https://github.com/Club-JDR/questmaster/commit/4b9fcbf4dadf1340c888472e1ad670b27267309a))
* address Sonar findings in routes, pip installs, and api auth ([80185af](https://github.com/Club-JDR/questmaster/commit/80185afdc2c7f05a2e4aaa048be660c1fffa1a7e))
* **admin/logs:** collapse stacktrace rows behind a detail modal ([b042ce9](https://github.com/Club-JDR/questmaster/commit/b042ce97ecafbcd5881a2b3ea0504f7bbe413f8d))
* **admin:** managing permissions is for admins only ([3167ce1](https://github.com/Club-JDR/questmaster/commit/3167ce16ff33441460e6af232c8ab9caa602ada5))
* **admin:** move discord_message.sent_at to a DB-side default ([b79c058](https://github.com/Club-JDR/questmaster/commit/b79c05881fb6e8fac492a1a0da7581759654d269))
* **admin:** prevent game-event action badges from wrapping and overflowing ([dc7f8d3](https://github.com/Club-JDR/questmaster/commit/dc7f8d34111bab4e72a4980431ee1f52256e8c05))
* **admin:** replace GM select with searchable typeahead ([d7d924c](https://github.com/Club-JDR/questmaster/commit/d7d924c9357729e30125bc1638ec2a25bade9d79))
* adress Sonar findings in fullcalendar code ([a17f8fa](https://github.com/Club-JDR/questmaster/commit/a17f8faf8cd819fc70da384316aa94a178dda59c))
* **api:** a game's activity log is no longer serialised with the game ([75d5dea](https://github.com/Club-JDR/questmaster/commit/75d5dea66e289eca2b832c1788623bf82186c15b))
* **api:** a game's Discord ids are its GM's and the admins' ([1d32409](https://github.com/Club-JDR/questmaster/commit/1d32409d77a6e952a57f992a6317ee4b3b55161b))
* **api:** authenticate with JWT only, drop the session-cookie fallback ([a3bf8c2](https://github.com/Club-JDR/questmaster/commit/a3bf8c2238210edae08f82b02df284c82e599fda))
* **api:** carrying players over needs the source campaign too ([ddbb398](https://github.com/Club-JDR/questmaster/commit/ddbb398b3cf7a915dc2e3a73569cd3df359153bc))
* **api:** make the health endpoint reflect actual DB/cache connectivity ([b3791df](https://github.com/Club-JDR/questmaster/commit/b3791dfd213a8fb48ebee2aa5f4e65312645ffa5))
* **api:** members see each other's public fields only ([f216fad](https://github.com/Club-JDR/questmaster/commit/f216fad189080a9f1dc83389acea24fd9c737ee5))
* **api:** open redirect after login, drafts readable by members, anonymous 500s ([5da43f2](https://github.com/Club-JDR/questmaster/commit/5da43f2903f5fbdd0d882e7c054cf7caf3dacfd2))
* **api:** the calendar answers 62 days at most ([049c37f](https://github.com/Club-JDR/questmaster/commit/049c37fff592dd13ca968393622dc3dcf4ef209f))
* audit findings to close before 2.0 ([7331b2e](https://github.com/Club-JDR/questmaster/commit/7331b2e7d3d7eb3a8e217406c3c7909bbf623066))
* audit findings to close with 2.0 ([efc755e](https://github.com/Club-JDR/questmaster/commit/efc755ed987c174e331f98831c0aaaf08c735766))
* **auth:** a write needs the player role at the time ([1f6a4f8](https://github.com/Club-JDR/questmaster/commit/1f6a4f81fc1062a555740a722d6c82c2578a2d47))
* **auth:** harden session cookie flags (secure + samesite) ([50afc76](https://github.com/Club-JDR/questmaster/commit/50afc76ac84b8ad14429a92e650b6052734ef65c))
* **auth:** remove the Discord token exchange endpoint ([23bb213](https://github.com/Club-JDR/questmaster/commit/23bb213382a759ace3b44074cbcaeee124181aea))
* **auth:** sessions survive Discord outages and lost refresh answers ([cf50282](https://github.com/Club-JDR/questmaster/commit/cf50282b65c55a698e5ac95a01ad7b101a5f27af))
* **auth:** stop looping deleted-but-logged-in users into repeated 404s ([8ce1b49](https://github.com/Club-JDR/questmaster/commit/8ce1b49ee89537aa3cee0214cbccbfeb1e79f43d))
* **ci:** copy built frontend assets before running tests ([9fad823](https://github.com/Club-JDR/questmaster/commit/9fad823571fc4fc7e9e76e2498b6e1212ba21e0d))
* **ci:** fix python version in black and set sonar host url ([45d930d](https://github.com/Club-JDR/questmaster/commit/45d930de04a764b2ea902f3dc8655a55f85d8a9b))
* **ci:** generate the public site's Nuxt types before the front tests, which compile against them ([d5b60ae](https://github.com/Club-JDR/questmaster/commit/d5b60aed5b9dc346da9a0ae81978418be01cdd34))
* **ci:** stop release job being skipped via transitive changes-job dependency ([c926001](https://github.com/Club-JDR/questmaster/commit/c926001da3075ac6822922c1ba5ec42562876bbd))
* **ci:** the docs job installs from the lockfile ([74eaece](https://github.com/Club-JDR/questmaster/commit/74eaecea5c2c8c5360b25e355b9d8c06349aea46))
* **ci:** tolerate slow Postgres first boot in compose healthchecks ([4cdd3af](https://github.com/Club-JDR/questmaster/commit/4cdd3afa4b5bab596377768f71461686b68c7798))
* **ci:** use tar pipe to avoid 555-permission error when extracting dist assets ([a9e18c9](https://github.com/Club-JDR/questmaster/commit/a9e18c998f4de4554a4042235de1bc6139e8c209))
* **client:** replace unused loop variable with _ ([3e88ae4](https://github.com/Club-JDR/questmaster/commit/3e88ae48b7bedee3c73fda134cb695deb11c749f))
* comparing a user, channel or game event with another type no longer raises ([d4e907a](https://github.com/Club-JDR/questmaster/commit/d4e907aeb5e96ba3678277c4c44d405d5b21b3df))
* **config:** fail fast when required env vars are missing ([a53b9d3](https://github.com/Club-JDR/questmaster/commit/a53b9d3f0a862ea48d176e956df18c90a2ea6e75))
* **config:** signing secrets of their own, 32 characters at least ([6307b2c](https://github.com/Club-JDR/questmaster/commit/6307b2cd818d7b0c8dea35868dfd4c93110bc7c0))
* **css:** match DaisyUI 5.5 :is() specificity in theme overrides ([48dd9cd](https://github.com/Club-JDR/questmaster/commit/48dd9cd24ea1e48370a518d04b29cfaefe4f8e1c))
* **db:** set pool_pre_ping and pool_recycle on the SQLAlchemy engine ([3a8cfbc](https://github.com/Club-JDR/questmaster/commit/3a8cfbc99b3c22af72c455e951d2fcf1f126aae1))
* **demo:** render the demo game page with the context the real view passes ([82f9e8e](https://github.com/Club-JDR/questmaster/commit/82f9e8e679f7668f0a2ae5149632e7475096ec43))
* **demo:** show nav buttons on all steps and fix dropdown timing on click ([a0298d2](https://github.com/Club-JDR/questmaster/commit/a0298d283aa17c770ec75ce5fc5d07c00fb336df))
* **demo:** stop baking demo game dates in at import time ([a2dd41f](https://github.com/Club-JDR/questmaster/commit/a2dd41f876d69a6111d04b73849f93074463cafd))
* **demo:** use ISO-string dates in fake games to match serialized shape ([7e8ef70](https://github.com/Club-JDR/questmaster/commit/7e8ef70ef8622b7ca7963aafa5aeae5e06cab33c))
* **deploy:** publish the front and the site on the loopback only ([8bc102e](https://github.com/Club-JDR/questmaster/commit/8bc102eea6c0e091b39ccbac996d1c37ec8c62f8))
* **deploy:** the host vhosts turn HTTP/2 on with `http2 on`, as nginx 1.26 on the new server expects ([92bbaeb](https://github.com/Club-JDR/questmaster/commit/92bbaeb97cf0f6c5659f89eb9543c0139d196cc2))
* **deps:** update dependency apscheduler to v3.11.3 ([#182](https://github.com/Club-JDR/questmaster/issues/182)) ([53d639d](https://github.com/Club-JDR/questmaster/commit/53d639d34b3b7ce436759307bcf505ccb4b1be78))
* **deps:** update dependency beautifulsoup4 to v4.15.0 ([6ae044f](https://github.com/Club-JDR/questmaster/commit/6ae044f36715fe1318ea79b82b99d22100a17ddd))
* **deps:** update dependency flask-caching to v2.4.1 ([87b0a08](https://github.com/Club-JDR/questmaster/commit/87b0a081bd6346ff17f13521a487a4b1b5487df2))
* **deps:** update dependency flask-caching to v2.5.0 ([#220](https://github.com/Club-JDR/questmaster/issues/220)) ([be14935](https://github.com/Club-JDR/questmaster/commit/be1493524632800ab1ac8db34d1415ad1306676a))
* **deps:** update dependency flask-caching to v2.5.1 ([0f6f7f8](https://github.com/Club-JDR/questmaster/commit/0f6f7f8d18037f3c8837ceb813fdc6ebb7121be5))
* **deps:** update dependency gunicorn to v26.2.0 ([#212](https://github.com/Club-JDR/questmaster/issues/212)) ([7edf9e7](https://github.com/Club-JDR/questmaster/commit/7edf9e7a38646f1b1b216a95e31c1d0f76d3d044))
* **deps:** update dependency markdown-it-py to v4 ([#216](https://github.com/Club-JDR/questmaster/issues/216)) ([1f23bbd](https://github.com/Club-JDR/questmaster/commit/1f23bbda00b4a79354d277b18c3138bebc5266f8))
* **deps:** update dependency marshmallow to v4.3.0 ([#174](https://github.com/Club-JDR/questmaster/issues/174)) ([1f2cebf](https://github.com/Club-JDR/questmaster/commit/1f2cebfe4f3027e78653d6cd76a139ebe089b473))
* **deps:** update dependency marshmallow to v4.3.1 ([902f3f4](https://github.com/Club-JDR/questmaster/commit/902f3f4ac4e95e43604941b9c892f4bc3d24bcf8))
* **deps:** update dependency nh3 to v0.3.6 ([45da806](https://github.com/Club-JDR/questmaster/commit/45da806cda6b48f5920dc2d2f9a13a5dec186121))
* **deps:** update dependency nh3 to v0.3.7 ([#217](https://github.com/Club-JDR/questmaster/issues/217)) ([d4de8b9](https://github.com/Club-JDR/questmaster/commit/d4de8b9547b7316ecbe68fcb359f7382093453ee))
* **deps:** update dependency psycopg to v3.3.4 ([#213](https://github.com/Club-JDR/questmaster/issues/213)) ([ae235b0](https://github.com/Club-JDR/questmaster/commit/ae235b0042e9731bd5f5019400d5b910738c9972))
* **deps:** update dependency psycopg to v3.3.5 ([#236](https://github.com/Club-JDR/questmaster/issues/236)) ([09d4d76](https://github.com/Club-JDR/questmaster/commit/09d4d760377cb3bbdf250f2ffc6e7c5bb75b971b))
* **deps:** update dependency psycopg to v3.3.8 ([3171e0c](https://github.com/Club-JDR/questmaster/commit/3171e0cf3028c4511f8dc8c3ef15bbdc1b20de86))
* **deps:** update dependency pydoclint to v0.8.6 ([#142](https://github.com/Club-JDR/questmaster/issues/142)) ([879deec](https://github.com/Club-JDR/questmaster/commit/879deec2f0f62a1e634aa26bda11204266f02cbf))
* **deps:** update dependency pydoclint to v0.9.1 ([#177](https://github.com/Club-JDR/questmaster/issues/177)) ([22113ff](https://github.com/Club-JDR/questmaster/commit/22113ff97185cdd94004f0f83e556417bec7c42e))
* **deps:** update dependency pyjwt to v2.15.1 ([2e5045b](https://github.com/Club-JDR/questmaster/commit/2e5045b8881224b148cef69e23a198c86378d1d3))
* **deps:** update dependency pytest to v9.1.1 ([fc40af7](https://github.com/Club-JDR/questmaster/commit/fc40af7d8ea36787d02ba871b571c32497b470ca))
* **deps:** update dependency python-dotenv to v1.2.3 ([9734e9e](https://github.com/Club-JDR/questmaster/commit/9734e9e8748baa826a92793ff448efd69de1d388))
* **deps:** update dependency python-slugify to v9 ([132f2be](https://github.com/Club-JDR/questmaster/commit/132f2bedc78cc8bfcd95ea106d878e67098651bc))
* **deps:** update dependency redis to v8 ([0df3979](https://github.com/Club-JDR/questmaster/commit/0df3979cf2e94e4b52f99d6bbfc40e96656529b7))
* **deps:** update dependency redis to v8.0.1 ([#179](https://github.com/Club-JDR/questmaster/issues/179)) ([f38dcdf](https://github.com/Club-JDR/questmaster/commit/f38dcdfcdbc8dce18f350c146dfd64a88c866963))
* **deps:** update dependency redis to v8.1.0 ([427830c](https://github.com/Club-JDR/questmaster/commit/427830ca48b1298edaeaa101be951ffe18e2e280))
* **deps:** update dependency theme-change to v3 ([#168](https://github.com/Club-JDR/questmaster/issues/168)) ([b9f4bef](https://github.com/Club-JDR/questmaster/commit/b9f4befeb3a68cdce16b56a0e8e794f5a5bfc5fd))
* **deps:** update dependency werkzeug to v3.1.8 ([83e4bb0](https://github.com/Club-JDR/questmaster/commit/83e4bb0855f4a47e2941d56611132fa8d2c103e8))
* **dev:** bind the dev databases and pgAdmin to the loopback ([4ec4903](https://github.com/Club-JDR/questmaster/commit/4ec49039b06c50215ef5ba5a7a5a1c476cb0dff9))
* **discord:** add timeouts to all outbound Discord/CDN calls ([7af5919](https://github.com/Club-JDR/questmaster/commit/7af59192aaa5afda748d66534637b0136b37744e))
* **discord:** cap the 429 retry sleep and make get_role() raise on miss ([dc0e9ac](https://github.com/Club-JDR/questmaster/commit/dc0e9ac4c1f6a957301fbb1e7c50a561d35ccd91))
* **discord:** give rate-limit retries their own budget, separate from real attempts ([a275582](https://github.com/Club-JDR/questmaster/commit/a275582a0b5e38ceadd009a2e7f58d7fd222084c))
* **discord:** links to QuestMaster follow QUESTMASTER_BASE_URL ([bef2386](https://github.com/Club-JDR/questmaster/commit/bef23869c660bd58da69f53f3ad0bdb9e660e678))
* **docker:** add --no-emit-project to app-test uv export ([7a69ab7](https://github.com/Club-JDR/questmaster/commit/7a69ab7142799a5e4f6aab16d77634d9f468c92f))
* **docker:** copy templates into frontend builder for Tailwind class scanning ([4181e64](https://github.com/Club-JDR/questmaster/commit/4181e640ea9fb3bb5fe6458e1af1608a1e3914e5))
* **docker:** drop the stray newline escape in the adduser command ([2ceae43](https://github.com/Club-JDR/questmaster/commit/2ceae43b5d10b137868e73f50bfe241309ab72ff))
* **docker:** set TZ env var to resolve tzlocal warning in container ([e7502cc](https://github.com/Club-JDR/questmaster/commit/e7502cc10cac7cd1e2fb3f9524ac9169120f4b7c))
* don't award trophies for games with no sessions held ([0ba3640](https://github.com/Club-JDR/questmaster/commit/0ba364091cb007e109321d6fe879c082df34d1f8)), closes [#223](https://github.com/Club-JDR/questmaster/issues/223)
* **e2e:** stop the flaky failures (worker recycling, axe during transitions) ([297f458](https://github.com/Club-JDR/questmaster/commit/297f458615246629f12fcced27b27dc24048427e))
* **embeds:** show "Consulter" button on closed game announcements ([7dbdd64](https://github.com/Club-JDR/questmaster/commit/7dbdd64cf90fa7529835b8c0d900dab6e1d44d18))
* event leaderboard color for players top 10 ([470d21d](https://github.com/Club-JDR/questmaster/commit/470d21d5784f37b83407f4942f8e1b22cd9d9dc4))
* **event:** a special event switched off loses its banner without a page reload ([d835ea9](https://github.com/Club-JDR/questmaster/commit/d835ea91f96fe580432a8712371daf59e02cb37b))
* **events:** record game events in the action's transaction ([5cd905d](https://github.com/Club-JDR/questmaster/commit/5cd905d6f1ca945c2062c47c6b77923e1bf11f8b))
* exclude placeholder "Inconnu" user from GM history and interest lists ([4d67477](https://github.com/Club-JDR/questmaster/commit/4d67477a6f0cf8de298c27d0fc580b08e45870c1)), closes [#222](https://github.com/Club-JDR/questmaster/issues/222)
* **front:** a view-as starts over in every tab ([c0f67cb](https://github.com/Club-JDR/questmaster/commit/c0f67cbaba9f6da49d66441cd14a481c0955fecf))
* **front:** restore the 3D tilt of the game cards ([be100ef](https://github.com/Club-JDR/questmaster/commit/be100ef38200ab6d63e753a4838798c285c708aa))
* **front:** scripts from QuestMaster only; security headers on the site ([ae33c02](https://github.com/Club-JDR/questmaster/commit/ae33c02ecb03f4ad33ff8f3fa7165009b7385499))
* **front:** the games pager no longer covers focused cards ([3b6907e](https://github.com/Club-JDR/questmaster/commit/3b6907e1888117377d9ef4d1a901bb564ef24134))
* **front:** the remove button stands out on players' avatars ([c833625](https://github.com/Club-JDR/questmaster/commit/c8336258612b3aee28783ececdee4b560ba32043))
* **front:** writes run once at a time through useAction ([3048e0c](https://github.com/Club-JDR/questmaster/commit/3048e0c618105bc6bc203f2ff9f30e20fed1c73f))
* **game:** improve game_event log messages for status transitions ([627e8ff](https://github.com/Club-JDR/questmaster/commit/627e8ff8fe8da01439f1e3330b27da2b3b6e2fba))
* **game:** prevent double trophy award on duplicate archive requests ([f6e3f7c](https://github.com/Club-JDR/questmaster/commit/f6e3f7c80d1b826a2b951aff9251d9eaaf804653))
* **game:** regenerate slug when renaming a draft game ([b8fcdf3](https://github.com/Club-JDR/questmaster/commit/b8fcdf3b4eb8567be4bf6d698a2ee0c19e153c75))
* games decide on their current state, in one transaction ([40811d9](https://github.com/Club-JDR/questmaster/commit/40811d987bcda4cf67917aaf5b230cc455f4c170))
* **games:** a cover image is an https URL ([1f7e98b](https://github.com/Club-JDR/questmaster/commit/1f7e98b98c200466f92ecf233680a3fb1b088626))
* **games:** address category-size drift and error-handling review findings ([9965312](https://github.com/Club-JDR/questmaster/commit/996531288eae753f168822cbf9e22c2d1b239410))
* **games:** allow managing registrations on open games without race ([9aac205](https://github.com/Club-JDR/questmaster/commit/9aac205bcf5d2edd1894a8bd601151c960502dd5))
* **games:** cap Discord notify message length ([6e6dbcb](https://github.com/Club-JDR/questmaster/commit/6e6dbcb1cf61b700c9b560bf1ccb05cc7157c4ae))
* **games:** cap request body size and validate the game img URL ([b70b913](https://github.com/Club-JDR/questmaster/commit/b70b9131b47ab3d1f7175f41b069a0046720db91))
* **games:** cap slug length so Discord role/channel names fit the 100-char limit ([509f634](https://github.com/Club-JDR/questmaster/commit/509f63411d16bfab1b472637330bfe6fffbf06fc))
* **games:** close gaps in the schedule-conflict check ([9a86e98](https://github.com/Club-JDR/questmaster/commit/9a86e989ee5a7f7a02d04b7aa3ca728c1eb3713e))
* **games:** convert _get_game_if_participant to raise instead of returning a Response ([f5ff6d6](https://github.com/Club-JDR/questmaster/commit/f5ff6d69ee7b9776a67d7aaa0fa85e49d9bcd42b))
* **games:** correct blueprint prefix in special-event search pagination ([c227a97](https://github.com/Club-JDR/questmaster/commit/c227a97b45bd8519b50a504b4339bca51e77b688))
* **games:** don't lie about trophies_awarded when awarding fails ([a39e2d9](https://github.com/Club-JDR/questmaster/commit/a39e2d9b9d52be973331d1832d71a548a928d289))
* **games:** don't re-run setup or delete channel on re-publish in direct mode ([af58d46](https://github.com/Club-JDR/questmaster/commit/af58d46f420802069c7cece74d40050f14044be4))
* **games:** guard against Discord role/channel names over 100 chars ([29c3bbe](https://github.com/Club-JDR/questmaster/commit/29c3bbec35667e30a5fa42e06e6f7a02fb8002be))
* **games:** guard draft publishing against past dates and draft sessions ([a0dcb09](https://github.com/Club-JDR/questmaster/commit/a0dcb095e71cf1272facd46c7e3c6eae8f8d5e40))
* **games:** guard session-date parsing and action lookup against malformed input ([e91c439](https://github.com/Club-JDR/questmaster/commit/e91c439ee1bd9cb1b45789fab6c7e045cf3f866a))
* **games:** migrate Game.date and GameSession.start/end to aware UTC ([72d5bc1](https://github.com/Club-JDR/questmaster/commit/72d5bc1aabcacd70a15ee0b92e44efe114963713))
* **games:** never award trophies for a draft game ([7440060](https://github.com/Club-JDR/questmaster/commit/7440060bfb0712115c2c6ef871ca447066ce3d12))
* **games:** raise instead of redirect on unauthorized game access ([a6e42a0](https://github.com/Club-JDR/questmaster/commit/a6e42a0f5ac13d17c7efb639f26c4dcd02fc69c7))
* **games:** raise NotFoundError from get_filtered_user_games on missing user ([1284632](https://github.com/Club-JDR/questmaster/commit/1284632e9a8bc9833e3dbe2d73d2dcc6ac76229f))
* **games:** stop trusting gm_id from the creation form ([9d2241e](https://github.com/Club-JDR/questmaster/commit/9d2241ed97ba875dbde3107b187c80a756adf8fd))
* **games:** validate session belongs to game before edit/delete ([1bb81b9](https://github.com/Club-JDR/questmaster/commit/1bb81b95a3af678b931f4125057f2c0d013caa36))
* **game:** the details page shows the game's frequency on mobile too ([2f9cc87](https://github.com/Club-JDR/questmaster/commit/2f9cc87a7c08b40f80b50fbb9cdb3b8af8659e2a))
* increase ambience icon size ([51c0ebf](https://github.com/Club-JDR/questmaster/commit/51c0ebfa87a9279a0a289be6601f6741b844d789))
* **kudos:** a report quotes every line of the message ([3d6368a](https://github.com/Club-JDR/questmaster/commit/3d6368a4023966c2e7b9fcd53b9a9f2e45588a31))
* **kudos:** an admin viewing as a member cannot write their kudos ([c528995](https://github.com/Club-JDR/questmaster/commit/c528995e0e5ba57afcd66004b9b8a863d2386f1d))
* **kudos:** two quick clicks on "Remercier" answer 409, not 500 ([55cbbce](https://github.com/Club-JDR/questmaster/commit/55cbbce15e86518f9c01aca05197fbc3adf41991))
* **memberships:** rate-limit the HelloAsso webhook per address and checkouts per member ([ef12bf9](https://github.com/Club-JDR/questmaster/commit/ef12bf9397b9dc49928bccb31d066720baa1441c))
* **migrations:** every migration goes back down to base and up again ([3b64295](https://github.com/Club-JDR/questmaster/commit/3b6429564d04d951c49f4ee12dd37c5b81f0c0e7))
* **models:** declare the game events' user index the migrations create ([28e6d9f](https://github.com/Club-JDR/questmaster/commit/28e6d9f2caa520643fdbcc281e961a7b726963ca))
* **moderation:** an infraction's message link must be https ([d99cbb1](https://github.com/Club-JDR/questmaster/commit/d99cbb130c0db3ef00a515a7d7cda7f19b9ffa1f))
* **nav:** disable "Poster une annonce" for GMs barred from posting, with a Jinja/Vue menu parity test ([efa1d00](https://github.com/Club-JDR/questmaster/commit/efa1d00cc9340fb955e956d709ec448db8f1866c))
* **nav:** no "None" before events without an emoji, parity test covers active events ([5d4e94f](https://github.com/Club-JDR/questmaster/commit/5d4e94f9ebda960159632808ca3bc56d90ad6d1b))
* **ops:** cap the DB pool and recycle gunicorn workers for small prod host ([82db29c](https://github.com/Club-JDR/questmaster/commit/82db29cd379055bbc94b8e8ffcae2c15cbf12a16))
* **perf:** never call Discord from user loads during web requests ([6add6ed](https://github.com/Club-JDR/questmaster/commit/6add6edeeb2369505c1639bfc0ee1545b9fce086))
* removing a player no longer opens a silently published game ([8e35dc9](https://github.com/Club-JDR/questmaster/commit/8e35dc9a1fa498b42f9d74a2430d79318bed6db5))
* **scheduler:** a job waiting behind another runs late instead of being skipped ([a55e793](https://github.com/Club-JDR/questmaster/commit/a55e793118fcf2d9cd55315f1b9c4d97b2ca521e))
* **scheduler:** lower profile-refresh batch size and make it configurable ([495eb6b](https://github.com/Club-JDR/questmaster/commit/495eb6b6a8f31300a15f03de148ca82e581d1d1e))
* **scheduler:** persist refreshed Discord profiles so admin shows real names ([09a4003](https://github.com/Club-JDR/questmaster/commit/09a40037d32319a96c220e72883d84e1fc157685))
* **scheduler:** remove healthcheck from scheduler ([6d6c351](https://github.com/Club-JDR/questmaster/commit/6d6c3519b77ef27aebc1b08976e6ad90788447f9))
* **scheduler:** run APScheduler in one dedicated compose service ([62b4eb2](https://github.com/Club-JDR/questmaster/commit/62b4eb2fd2d43402ee53117727838ac82c9740a0))
* secrets are redacted from logged tracebacks too ([0bae666](https://github.com/Club-JDR/questmaster/commit/0bae6667574d919b778d5f35414639a0d4d90802))
* **security:** autoescape .j2 templates to prevent stored XSS ([9cd641e](https://github.com/Club-JDR/questmaster/commit/9cd641ecf44a82735124df12575b8f99aa1d64b9))
* sessions of 10 to 24 hours can be saved ([59d6bc2](https://github.com/Club-JDR/questmaster/commit/59d6bc209a0da41d704420108c10f9c6e37468cb))
* **sessions:** use human-readable datetime format in session notifications ([b1512bf](https://github.com/Club-JDR/questmaster/commit/b1512bf357fba053934dc588f1059b9cc9b622eb))
* **site:** captions under their image, not beside it (mobile pass) ([6e195d5](https://github.com/Club-JDR/questmaster/commit/6e195d5a1c550d58153aff036e9bb390d10229e1))
* **site:** changing published content and redirections needs site.publish ([6a5c5a1](https://github.com/Club-JDR/questmaster/commit/6a5c5a1517a768e7dd38c1b0a63eb228871b5325))
* **site:** prevent overflow on small screens ([73d1036](https://github.com/Club-JDR/questmaster/commit/73d1036fd0530b25489c9dd6102803c7dbd8c4f0))
* **site:** render HTML mixed with Markdown in site content ([3ede401](https://github.com/Club-JDR/questmaster/commit/3ede40185fcccc58b370132db3e3998e6d428853))
* **site:** screen readers hear the games' full date, news and sub-page titles first as headings ([0f60aaa](https://github.com/Club-JDR/questmaster/commit/0f60aaa52c865b9439b23a656d7bb2e9b0915adc))
* **site:** show stored user names instead of fetching Discord profiles ([9b6ace7](https://github.com/Club-JDR/questmaster/commit/9b6ace793e5cac4e8b27d37c66c089aaa5ec0544))
* **site:** the hexagon's month keeps its own colour and size ([815cfe0](https://github.com/Club-JDR/questmaster/commit/815cfe08f3d875a014072d23e9814da7d7ade485))
* **sonar:** address SonarCloud's first analysis: [[ ]] and named arguments in the deploy scripts, the grant repository no longer overrides add(), npm-pinned Playwright install in CI ([41e4b34](https://github.com/Club-JDR/questmaster/commit/41e4b34dd01145034485109034ef58d490f84069))
* **sonar:** await-or-void promises, explicit dialog button type, Number.NaN, linear email regex ([05a43fd](https://github.com/Club-JDR/questmaster/commit/05a43fd6b00f4e39d4d6f1c2a2b2ee88ff66b27f))
* **sonar:** DiscordCommand audience prop, explicit date sort; mute findings reviewed as safe ([6e21b32](https://github.com/Club-JDR/questmaster/commit/6e21b326173678d9b9d97cf822c95cee48eb52a2))
* **sonar:** mute the reviewed MouseEventWithoutKeyboardEquivalent false positives (keyboard paths exist), the quality gate's only failing condition ([70d346d](https://github.com/Club-JDR/questmaster/commit/70d346de26bf1b67cfc599e55a35288fb2465d41))
* **sonar:** sanitize logged trophy names and associate form inputs with labels ([#176](https://github.com/Club-JDR/questmaster/issues/176)) ([794d69f](https://github.com/Club-JDR/questmaster/commit/794d69f0b7a89c489312f6d6283f559b6a4371f4))
* **stats:** correct play-time inflation and miscounts ([4acfc31](https://github.com/Club-JDR/questmaster/commit/4acfc3160cdba58fa73e75991165d950163f4870))
* **stats:** keep monthly tab active when paging through months ([9fae7bb](https://github.com/Club-JDR/questmaster/commit/9fae7bb1c8fe14a24e4c8ef812a58ed21e53a5e8))
* **stats:** stabilize cache key for monthly stats ([2c8a6d5](https://github.com/Club-JDR/questmaster/commit/2c8a6d5e316e98875de650a4811fb41f0f2f7069))
* **stats:** the profile's network leaves out former members too ([d05d927](https://github.com/Club-JDR/questmaster/commit/d05d9272c5106b3f22563f5b6a718e3d85183cc7))
* **templates:** compute per-session duration via duration_hours filter, handles serialized ISO strings ([3caf371](https://github.com/Club-JDR/questmaster/commit/3caf3719f57e77bf82a2a3dec9792198f9aac1d1))
* **templates:** fallback to placeholder on broken game image URLs ([ce8d994](https://github.com/Club-JDR/questmaster/commit/ce8d99477610886d268b06a0f671afc39c50cf6d))
* **templates:** replace details/summary with daisyui collapse to prevent dropdown handler interference ([4158d07](https://github.com/Club-JDR/questmaster/commit/4158d071e2fb8d1aae2ee86ff196090fec982115))
* **templates:** return datetime from now() global so session sort works ([7e8ef70](https://github.com/Club-JDR/questmaster/commit/7e8ef70ef8622b7ca7963aafa5aeae5e06cab33c))
* **templates:** show "joueur·euse" label for register/unregister events instead of "par" ([7e41316](https://github.com/Club-JDR/questmaster/commit/7e41316496b08b057045bdcde946b99f2dec2936))
* **tests:** align session date assertions with data-* attribute format ([c074cf9](https://github.com/Club-JDR/questmaster/commit/c074cf9de4591bb2fa971a446c5faa816676761f))
* **tests:** align test expectations with DaisyUI template and model changes ([5673047](https://github.com/Club-JDR/questmaster/commit/567304771e5ef27e160b9061599e8c1774890152))
* **tests:** flush the log queue before dropping the tables, so CI no longer prints "relation app_log does not exist" logging errors ([2a622fc](https://github.com/Club-JDR/questmaster/commit/2a622fcffa7c034da7a919c136e3173479f406a4))
* **tests:** make current-month stats test resist shared-DB pollution ([7a6343a](https://github.com/Club-JDR/questmaster/commit/7a6343a530b9113684bb8f3024d90e3beba81355))
* **tests:** reset the special_event id sequence past its reserved fixture id ([8035a71](https://github.com/Club-JDR/questmaster/commit/8035a71c3706385c4031d3e1ab8085650d9821d6))
* **tests:** use /annonces/cards/ endpoint for card-content assertions ([d15f86f](https://github.com/Club-JDR/questmaster/commit/d15f86f1f288a6ef579775e9fe85b585046fd753))
* the audit's remaining findings ([c2021f8](https://github.com/Club-JDR/questmaster/commit/c2021f8de39e2c618d96bbb71581db7971ec8f85))
* **theme:** fix FOUC with inline script, wire theme-change to toggle for persistence ([9ae113f](https://github.com/Club-JDR/questmaster/commit/9ae113f9c7ee336941acef9d5e4ee686b5dcdd70))
* **theme:** respect OS dark mode preference when no theme is stored in localStorage ([52289b6](https://github.com/Club-JDR/questmaster/commit/52289b61910a9aa99a3f5c6a12db55434f94fc0a))
* timezone, error-handling, and duplication issues from code review ([f865b13](https://github.com/Club-JDR/questmaster/commit/f865b13e8028a9f2b8705f256784da43adecd2a1))
* two admins can save a new setting at once ([ba4d758](https://github.com/Club-JDR/questmaster/commit/ba4d758280d2e11128a522b80fce59c5676808a5))
* **ui:** a dialog takes the focus on Safari too ([64efed6](https://github.com/Club-JDR/questmaster/commit/64efed68e6c88f09eaac42eeb027908412c54531))
* **ui:** accessibility, perf and consistency improvements ([3e0d9ea](https://github.com/Club-JDR/questmaster/commit/3e0d9ea692c43b7d9f0e3886d259a43a25c16008))
* **ui:** hardcode navbar color to be consistent across themes ([3bf4dfa](https://github.com/Club-JDR/questmaster/commit/3bf4dfa081496b04dcd590efe842393660ee0e71))
* **ui:** improve game card title legibility ([64d5ae2](https://github.com/Club-JDR/questmaster/commit/64d5ae26b0d8d1302d648d13e8fe3b9bef76ad53))
* **ui:** load Vite bundles as ES modules ([d1b6c86](https://github.com/Club-JDR/questmaster/commit/d1b6c861f81788962190f444d1e9942e916f2f5f))
* **ui:** make draft/save button always visible with btn-outline ([6da9bf2](https://github.com/Club-JDR/questmaster/commit/6da9bf2005e4fdc35644200c546b4902a1af1994))
* **ui:** the manage button stands out and the report button turns red ([00ae81d](https://github.com/Club-JDR/questmaster/commit/00ae81dd05f9083f1292dfd36ed9cb7552c66cde))


### Performance Improvements

* **discord:** reuse a pooled requests.Session in the Discord client ([fd96d3e](https://github.com/Club-JDR/questmaster/commit/fd96d3e917d6cc14522289633c18d4104cc76cd7))
* eager-load game list relations, add game list indexes, guard N+1 with query-count tests ([27758a4](https://github.com/Club-JDR/questmaster/commit/27758a494acdb5576e9890131dde497e22abfc8d))
* **logging:** move DB/webhook log writes off the request thread ([e4fa8cf](https://github.com/Club-JDR/questmaster/commit/e4fa8cff5155c3a22f749af84385379d7628d3df))
* **preferences:** known ids checked in one query, 200 at most ([f179afd](https://github.com/Club-JDR/questmaster/commit/f179afd896a33b5746691e89f097fc5c09ab3002))
* **site:** cache the pages a minute, served stale while the API is away ([db875cc](https://github.com/Club-JDR/questmaster/commit/db875cce494e4e95ba70f84b80143173dc63228b))
* **site:** the SEO check compares titles and slugs without loading the bodies ([154fb21](https://github.com/Club-JDR/questmaster/commit/154fb2181a4bf7d89ec2b8cffda6c2c17d013556))


### Documentation

* architecture overview, fronts, qm/ and deployment pages; strict mkdocs build ([20808b3](https://github.com/Club-JDR/questmaster/commit/20808b39e8c53937c4d0ed23027c03a897668918))
* document RBAC, dashboard, and Discord category auto-provisioning ([fe7278c](https://github.com/Club-JDR/questmaster/commit/fe7278c1f6a4b5581c9ff25b9d0760673f244d79))
* document the public site, its CMS and the shared core helpers; keep the write API ([7f1a3d2](https://github.com/Club-JDR/questmaster/commit/7f1a3d2a4597e166433a2833e2948e3adcbadedc))
* drop references to private planning notes ([7e4a3ed](https://github.com/Club-JDR/questmaster/commit/7e4a3ed3a70fbaca3c85d793e64035515b9811b3))
* drop references to the site plan document from code comments ([04faa46](https://github.com/Club-JDR/questmaster/commit/04faa46084da71e2a6ca610609843627f25e006b))
* **gratitude:** moderators read a member's letters with their writers, anonymous ones included ([1f573e8](https://github.com/Club-JDR/questmaster/commit/1f573e8bf9511425a68f68cb9568f3ec7c907969))
* **memberships:** joining with HelloAsso, its admin page, setup and deployment ([a95cf36](https://github.com/Club-JDR/questmaster/commit/a95cf361baf911ff24adebf6ae83f79b1ee3d2d7))
* refresh documentation to match current status ([50b5aca](https://github.com/Club-JDR/questmaster/commit/50b5acaf4d5d4906d0adbd989f0516ad5cb2fc98))
* **site:** friendlier home page copy, HelloAsso partnership, membership section at page width ([06afd02](https://github.com/Club-JDR/questmaster/commit/06afd023ddc4f868f0abed4313108ce55bcdd7ea))
* the architecture pages catch up with the code ([7014a7a](https://github.com/Club-JDR/questmaster/commit/7014a7a80fc810ba669d8fe9849d859e8c488d20))
* the gratitude delivery job, permission key constants, every write refused under view-as ([b673d1a](https://github.com/Club-JDR/questmaster/commit/b673d1a67d645b8cd65c9383942b6a33468e1186))


### Miscellaneous Chores

* mark the rewrite for 2.0.0 ([dfe07bf](https://github.com/Club-JDR/questmaster/commit/dfe07bffa6860bcdc7b9428089a1b503d512d5e1))


### Code Refactoring

* extract shared domain into core package ([7d95c23](https://github.com/Club-JDR/questmaster/commit/7d95c23f57d458389ff410e0e460eee918559a83))
* rename website package to qm ([7016adf](https://github.com/Club-JDR/questmaster/commit/7016adf36a036a29539f68536246b802e303bcfe))

## [1.8.1](https://github.com/Club-JDR/questmaster/compare/v1.8.0...v1.8.1) (2026-08-30)


### Bug Fixes

* **admin:** replace GM select with searchable typeahead ([d7d924c](https://github.com/Club-JDR/questmaster/commit/d7d924c9357729e30125bc1638ec2a25bade9d79))
* **deps:** update dependency flask-caching to v2.5.0 ([#220](https://github.com/Club-JDR/questmaster/issues/220)) ([be14935](https://github.com/Club-JDR/questmaster/commit/be1493524632800ab1ac8db34d1415ad1306676a))
* **deps:** update dependency gunicorn to v26.2.0 ([#212](https://github.com/Club-JDR/questmaster/issues/212)) ([7edf9e7](https://github.com/Club-JDR/questmaster/commit/7edf9e7a38646f1b1b216a95e31c1d0f76d3d044))
* **deps:** update dependency markdown-it-py to v4 ([#216](https://github.com/Club-JDR/questmaster/issues/216)) ([1f23bbd](https://github.com/Club-JDR/questmaster/commit/1f23bbda00b4a79354d277b18c3138bebc5266f8))
* **deps:** update dependency nh3 to v0.3.7 ([#217](https://github.com/Club-JDR/questmaster/issues/217)) ([d4de8b9](https://github.com/Club-JDR/questmaster/commit/d4de8b9547b7316ecbe68fcb359f7382093453ee))
* **deps:** update dependency psycopg to v3.3.4 ([#213](https://github.com/Club-JDR/questmaster/issues/213)) ([ae235b0](https://github.com/Club-JDR/questmaster/commit/ae235b0042e9731bd5f5019400d5b910738c9972))
* don't award trophies for games with no sessions held ([0ba3640](https://github.com/Club-JDR/questmaster/commit/0ba364091cb007e109321d6fe879c082df34d1f8)), closes [#223](https://github.com/Club-JDR/questmaster/issues/223)
* exclude placeholder "Inconnu" user from GM history and interest lists ([4d67477](https://github.com/Club-JDR/questmaster/commit/4d67477a6f0cf8de298c27d0fc580b08e45870c1)), closes [#222](https://github.com/Club-JDR/questmaster/issues/222)
* **scheduler:** remove healthcheck from scheduler ([6d6c351](https://github.com/Club-JDR/questmaster/commit/6d6c3519b77ef27aebc1b08976e6ad90788447f9))
* **stats:** keep monthly tab active when paging through months ([9fae7bb](https://github.com/Club-JDR/questmaster/commit/9fae7bb1c8fe14a24e4c8ef812a58ed21e53a5e8))

## [1.8.0](https://github.com/Club-JDR/questmaster/compare/v1.7.1...v1.8.0) (2026-08-22)


### Features

* **admin:** add cache-clearing CLI command and admin settings panel ([d199cee](https://github.com/Club-JDR/questmaster/commit/d199cee6d98fee41cdf7523d5b53bd65c02fe069))
* **admin:** let a superuser admin view-as another user ([e8f1757](https://github.com/Club-JDR/questmaster/commit/e8f175748aaf346bc188a5cbe9ecd16266d34603))
* **admin:** let an admin manually award or revoke trophies for an archived game ([b983480](https://github.com/Club-JDR/questmaster/commit/b9834806c25509b03b0b6feffa7fa34c026de028))
* **badges:** add per-event leaderboard tab to the badge classement page ([f9f4662](https://github.com/Club-JDR/questmaster/commit/f9f4662d559e23587a10d7ef51876c3ab5373319))
* **ci:** skip lint and tests when only docs, templates or workflows change ([71e13b3](https://github.com/Club-JDR/questmaster/commit/71e13b3d20b5404b09655276c716faba70165de8))
* **discord:** /avertir and /infractions moderation slash commands ([d97e8c7](https://github.com/Club-JDR/questmaster/commit/d97e8c7f0bdca9f77bf62e3df7db29e2f2de0010))
* **discord:** sidekick bot to run QuestMaster actions via slash commands ([0cdaea3](https://github.com/Club-JDR/questmaster/commit/0cdaea3be69b20c8bda747d3395dfbea00e909a6))
* **games:** add a placeholder for additional info in the game form ([8c13c9d](https://github.com/Club-JDR/questmaster/commit/8c13c9d864d8bbff0883ff7766968f45fae740d5))
* **games:** add open-to-viewers flag with spectator follow + agenda ([9334ec7](https://github.com/Club-JDR/questmaster/commit/9334ec7fb99ff73ab016944217547191b66bdc10))
* **games:** allow switching a published game between one-shot and campaign ([d090817](https://github.com/Club-JDR/questmaster/commit/d0908176cc80f9f56f9d78e73754742ba9f330a4))
* **games:** block self-registration on a schedule conflict ([baf15fb](https://github.com/Club-JDR/questmaster/commit/baf15fbfa2938b4711ddd256822f9ca5df5bc4b0))
* **games:** let a GM branch a campaign into a quick replacement one-shot ([81cff83](https://github.com/Club-JDR/questmaster/commit/81cff8364ccb658c1783fcf91bb9933c0ba6543b))
* **games:** per-user defaults for the game creation form ([7e53aa9](https://github.com/Club-JDR/questmaster/commit/7e53aa9a292a05dae248abed94a539aa5a120b99))
* **games:** persist whether trophies were awarded on archive ([dfe55f4](https://github.com/Club-JDR/questmaster/commit/dfe55f45663d0976a8b1c279b6769f59c395ed78))
* **games:** render description/complement as sanitized Markdown ([1599a4f](https://github.com/Club-JDR/questmaster/commit/1599a4fb0e6c570b19b608208bfd4631a701b20d))
* **moderation:** in-app infractions to replace Mee6 !warn / !infractions ([39fdcf5](https://github.com/Club-JDR/questmaster/commit/39fdcf56b47540d7674f5f0573d31cbe1df267fc))
* **systems:** add public system pages with lightweight matchmaking ([84c66e0](https://github.com/Club-JDR/questmaster/commit/84c66e08550ee80356c1cf4e6847abd619185aa2))
* **users:** let admins block a GM from posting games ([1af7c93](https://github.com/Club-JDR/questmaster/commit/1af7c93a523b71ece9331e0b3e623fbe882b9b6c))


### Bug Fixes

* **admin:** move discord_message.sent_at to a DB-side default ([b79c058](https://github.com/Club-JDR/questmaster/commit/b79c05881fb6e8fac492a1a0da7581759654d269))
* **admin:** prevent game-event action badges from wrapping and overflowing ([dc7f8d3](https://github.com/Club-JDR/questmaster/commit/dc7f8d34111bab4e72a4980431ee1f52256e8c05))
* **api:** make the health endpoint reflect actual DB/cache connectivity ([b3791df](https://github.com/Club-JDR/questmaster/commit/b3791dfd213a8fb48ebee2aa5f4e65312645ffa5))
* **auth:** harden session cookie flags (secure + samesite) ([50afc76](https://github.com/Club-JDR/questmaster/commit/50afc76ac84b8ad14429a92e650b6052734ef65c))
* **auth:** stop looping deleted-but-logged-in users into repeated 404s ([8ce1b49](https://github.com/Club-JDR/questmaster/commit/8ce1b49ee89537aa3cee0214cbccbfeb1e79f43d))
* **ci:** stop release job being skipped via transitive changes-job dependency ([c926001](https://github.com/Club-JDR/questmaster/commit/c926001da3075ac6822922c1ba5ec42562876bbd))
* **ci:** tolerate slow Postgres first boot in compose healthchecks ([4cdd3af](https://github.com/Club-JDR/questmaster/commit/4cdd3afa4b5bab596377768f71461686b68c7798))
* **config:** fail fast when required env vars are missing ([a53b9d3](https://github.com/Club-JDR/questmaster/commit/a53b9d3f0a862ea48d176e956df18c90a2ea6e75))
* **db:** set pool_pre_ping and pool_recycle on the SQLAlchemy engine ([3a8cfbc](https://github.com/Club-JDR/questmaster/commit/3a8cfbc99b3c22af72c455e951d2fcf1f126aae1))
* **demo:** stop baking demo game dates in at import time ([a2dd41f](https://github.com/Club-JDR/questmaster/commit/a2dd41f876d69a6111d04b73849f93074463cafd))
* **deps:** update dependency marshmallow to v4.3.1 ([902f3f4](https://github.com/Club-JDR/questmaster/commit/902f3f4ac4e95e43604941b9c892f4bc3d24bcf8))
* **deps:** update dependency nh3 to v0.3.6 ([45da806](https://github.com/Club-JDR/questmaster/commit/45da806cda6b48f5920dc2d2f9a13a5dec186121))
* **deps:** update dependency python-dotenv to v1.2.3 ([9734e9e](https://github.com/Club-JDR/questmaster/commit/9734e9e8748baa826a92793ff448efd69de1d388))
* **deps:** update dependency redis to v8.1.0 ([427830c](https://github.com/Club-JDR/questmaster/commit/427830ca48b1298edaeaa101be951ffe18e2e280))
* **discord:** add timeouts to all outbound Discord/CDN calls ([7af5919](https://github.com/Club-JDR/questmaster/commit/7af59192aaa5afda748d66534637b0136b37744e))
* **discord:** cap the 429 retry sleep and make get_role() raise on miss ([dc0e9ac](https://github.com/Club-JDR/questmaster/commit/dc0e9ac4c1f6a957301fbb1e7c50a561d35ccd91))
* **discord:** give rate-limit retries their own budget, separate from real attempts ([a275582](https://github.com/Club-JDR/questmaster/commit/a275582a0b5e38ceadd009a2e7f58d7fd222084c))
* event leaderboard color for players top 10 ([470d21d](https://github.com/Club-JDR/questmaster/commit/470d21d5784f37b83407f4942f8e1b22cd9d9dc4))
* **games:** address category-size drift and error-handling review findings ([9965312](https://github.com/Club-JDR/questmaster/commit/996531288eae753f168822cbf9e22c2d1b239410))
* **games:** allow managing registrations on open games without race ([9aac205](https://github.com/Club-JDR/questmaster/commit/9aac205bcf5d2edd1894a8bd601151c960502dd5))
* **games:** cap Discord notify message length ([6e6dbcb](https://github.com/Club-JDR/questmaster/commit/6e6dbcb1cf61b700c9b560bf1ccb05cc7157c4ae))
* **games:** cap request body size and validate the game img URL ([b70b913](https://github.com/Club-JDR/questmaster/commit/b70b9131b47ab3d1f7175f41b069a0046720db91))
* **games:** close gaps in the schedule-conflict check ([9a86e98](https://github.com/Club-JDR/questmaster/commit/9a86e989ee5a7f7a02d04b7aa3ca728c1eb3713e))
* **games:** convert _get_game_if_participant to raise instead of returning a Response ([f5ff6d6](https://github.com/Club-JDR/questmaster/commit/f5ff6d69ee7b9776a67d7aaa0fa85e49d9bcd42b))
* **games:** correct blueprint prefix in special-event search pagination ([c227a97](https://github.com/Club-JDR/questmaster/commit/c227a97b45bd8519b50a504b4339bca51e77b688))
* **games:** don't lie about trophies_awarded when awarding fails ([a39e2d9](https://github.com/Club-JDR/questmaster/commit/a39e2d9b9d52be973331d1832d71a548a928d289))
* **games:** guard against Discord role/channel names over 100 chars ([29c3bbe](https://github.com/Club-JDR/questmaster/commit/29c3bbec35667e30a5fa42e06e6f7a02fb8002be))
* **games:** guard session-date parsing and action lookup against malformed input ([e91c439](https://github.com/Club-JDR/questmaster/commit/e91c439ee1bd9cb1b45789fab6c7e045cf3f866a))
* **games:** migrate Game.date and GameSession.start/end to aware UTC ([72d5bc1](https://github.com/Club-JDR/questmaster/commit/72d5bc1aabcacd70a15ee0b92e44efe114963713))
* **games:** never award trophies for a draft game ([7440060](https://github.com/Club-JDR/questmaster/commit/7440060bfb0712115c2c6ef871ca447066ce3d12))
* **games:** raise instead of redirect on unauthorized game access ([a6e42a0](https://github.com/Club-JDR/questmaster/commit/a6e42a0f5ac13d17c7efb639f26c4dcd02fc69c7))
* **games:** raise NotFoundError from get_filtered_user_games on missing user ([1284632](https://github.com/Club-JDR/questmaster/commit/1284632e9a8bc9833e3dbe2d73d2dcc6ac76229f))
* **games:** stop trusting gm_id from the creation form ([9d2241e](https://github.com/Club-JDR/questmaster/commit/9d2241ed97ba875dbde3107b187c80a756adf8fd))
* **games:** validate session belongs to game before edit/delete ([1bb81b9](https://github.com/Club-JDR/questmaster/commit/1bb81b95a3af678b931f4125057f2c0d013caa36))
* **ops:** cap the DB pool and recycle gunicorn workers for small prod host ([82db29c](https://github.com/Club-JDR/questmaster/commit/82db29cd379055bbc94b8e8ffcae2c15cbf12a16))
* **scheduler:** run APScheduler in one dedicated compose service ([62b4eb2](https://github.com/Club-JDR/questmaster/commit/62b4eb2fd2d43402ee53117727838ac82c9740a0))
* **security:** autoescape .j2 templates to prevent stored XSS ([9cd641e](https://github.com/Club-JDR/questmaster/commit/9cd641ecf44a82735124df12575b8f99aa1d64b9))
* **tests:** make current-month stats test resist shared-DB pollution ([7a6343a](https://github.com/Club-JDR/questmaster/commit/7a6343a530b9113684bb8f3024d90e3beba81355))
* **tests:** reset the special_event id sequence past its reserved fixture id ([8035a71](https://github.com/Club-JDR/questmaster/commit/8035a71c3706385c4031d3e1ab8085650d9821d6))
* timezone, error-handling, and duplication issues from code review ([f865b13](https://github.com/Club-JDR/questmaster/commit/f865b13e8028a9f2b8705f256784da43adecd2a1))


### Performance Improvements

* **discord:** reuse a pooled requests.Session in the Discord client ([fd96d3e](https://github.com/Club-JDR/questmaster/commit/fd96d3e917d6cc14522289633c18d4104cc76cd7))
* **logging:** move DB/webhook log writes off the request thread ([e4fa8cf](https://github.com/Club-JDR/questmaster/commit/e4fa8cff5155c3a22f749af84385379d7628d3df))

## [1.7.1](https://github.com/Club-JDR/questmaster/compare/v1.7.0...v1.7.1) (2026-07-14)


### Bug Fixes

* **admin/logs:** collapse stacktrace rows behind a detail modal ([b042ce9](https://github.com/Club-JDR/questmaster/commit/b042ce97ecafbcd5881a2b3ea0504f7bbe413f8d))
* **deps:** update dependency flask-caching to v2.4.1 ([87b0a08](https://github.com/Club-JDR/questmaster/commit/87b0a081bd6346ff17f13521a487a4b1b5487df2))
* **embeds:** show "Consulter" button on closed game announcements ([7dbdd64](https://github.com/Club-JDR/questmaster/commit/7dbdd64cf90fa7529835b8c0d900dab6e1d44d18))
* **games:** cap slug length so Discord role/channel names fit the 100-char limit ([509f634](https://github.com/Club-JDR/questmaster/commit/509f63411d16bfab1b472637330bfe6fffbf06fc))
* **games:** don't re-run setup or delete channel on re-publish in direct mode ([af58d46](https://github.com/Club-JDR/questmaster/commit/af58d46f420802069c7cece74d40050f14044be4))
* **games:** guard draft publishing against past dates and draft sessions ([a0dcb09](https://github.com/Club-JDR/questmaster/commit/a0dcb095e71cf1272facd46c7e3c6eae8f8d5e40))
* **scheduler:** lower profile-refresh batch size and make it configurable ([495eb6b](https://github.com/Club-JDR/questmaster/commit/495eb6b6a8f31300a15f03de148ca82e581d1d1e))
* **stats:** correct play-time inflation and miscounts ([4acfc31](https://github.com/Club-JDR/questmaster/commit/4acfc3160cdba58fa73e75991165d950163f4870))


### Documentation

* refresh documentation to match current status ([50b5aca](https://github.com/Club-JDR/questmaster/commit/50b5acaf4d5d4906d0adbd989f0516ad5cb2fc98))

## [1.7.0](https://github.com/Club-JDR/questmaster/compare/v1.6.0...v1.7.0) (2026-07-03)


### Features

* **admin:** add granular permissions (RBAC) for delegated admin access ([c799d3a](https://github.com/Club-JDR/questmaster/commit/c799d3a2c8bc6bf386bdc714bc8695660f88a3b5))
* **channels:** reconcile, create, and auto-provision Discord categories ([fe27c60](https://github.com/Club-JDR/questmaster/commit/fe27c6060d5da5c43bc0299473bc9ea696d0c5ce))
* **dashboard:** agenda-first personalised landing dashboard ([24af753](https://github.com/Club-JDR/questmaster/commit/24af753149dc911410c19a051e3ed83e223adf38))
* **discord:** add direct channel permissions mode and GM notify button ([579bbdf](https://github.com/Club-JDR/questmaster/commit/579bbdfec7647fdf07855189e0d76ef0fd735744))
* **discord:** multi-embed messages with link buttons ([8bfb3f7](https://github.com/Club-JDR/questmaster/commit/8bfb3f7194f3cae1815883af23f6b27bbcfac9cf))
* **games:** normalise imgur page URLs to direct image links on the game form ([444976c](https://github.com/Club-JDR/questmaster/commit/444976ca5f311ee16ca65409cbcaedf0ca72dcc8))
* **logging:** persist app logs with admin browsing page ([#188](https://github.com/Club-JDR/questmaster/issues/188)) ([2ec706d](https://github.com/Club-JDR/questmaster/commit/2ec706da3712a38d178db1b5b87f402785a46464))
* **settings:** make card-grid page size admin-configurable ([0da1eaa](https://github.com/Club-JDR/questmaster/commit/0da1eaab13e13db94e6d7ebefd8198108a718cc0))
* **stats:** app-wide overview on the statistics page ([f6ab7a0](https://github.com/Club-JDR/questmaster/commit/f6ab7a00dc3fcec57edeb8485d7ab64c476908f4))
* **users:** add and search users by Discord username ([c11fb22](https://github.com/Club-JDR/questmaster/commit/c11fb224857356d90e1b4ca84df2e0ef6c07ca81))


### Bug Fixes

* **deps:** update dependency apscheduler to v3.11.3 ([#182](https://github.com/Club-JDR/questmaster/issues/182)) ([53d639d](https://github.com/Club-JDR/questmaster/commit/53d639d34b3b7ce436759307bcf505ccb4b1be78))
* **deps:** update dependency pydoclint to v0.9.1 ([#177](https://github.com/Club-JDR/questmaster/issues/177)) ([22113ff](https://github.com/Club-JDR/questmaster/commit/22113ff97185cdd94004f0f83e556417bec7c42e))
* **deps:** update dependency redis to v8.0.1 ([#179](https://github.com/Club-JDR/questmaster/issues/179)) ([f38dcdf](https://github.com/Club-JDR/questmaster/commit/f38dcdfcdbc8dce18f350c146dfd64a88c866963))
* **scheduler:** persist refreshed Discord profiles so admin shows real names ([09a4003](https://github.com/Club-JDR/questmaster/commit/09a40037d32319a96c220e72883d84e1fc157685))


### Documentation

* document RBAC, dashboard, and Discord category auto-provisioning ([fe7278c](https://github.com/Club-JDR/questmaster/commit/fe7278c1f6a4b5581c9ff25b9d0760673f244d79))

## [1.6.0](https://github.com/Club-JDR/questmaster/compare/v1.5.1...v1.6.0) (2026-06-20)


### Features

* **a11y:** WCAG 2.2 AA pass over the public UI ([9cc2615](https://github.com/Club-JDR/questmaster/commit/9cc2615f68382322fb739a838a0c793a2142da05))
* **admin:** add one-click trophy increment/decrement ([ce54c34](https://github.com/Club-JDR/questmaster/commit/ce54c3499b9ea12cdd5a92feffeb991e1732691e))
* **admin:** add search and pagination to admin list views ([01ba5b9](https://github.com/Club-JDR/questmaster/commit/01ba5b94f70be858b5d2670fe2b864c141ce220b))
* **admin:** link GM name in games list to user games page ([ec64858](https://github.com/Club-JDR/questmaster/commit/ec6485827e62026a1fd28d43e3218b7f83579778))
* **admin:** list games for a specific special event ([d2b7877](https://github.com/Club-JDR/questmaster/commit/d2b7877e4bb526cb8d647c4e5911075ea41e9327))
* **admin:** list games per user (as GM and as player) ([efe457f](https://github.com/Club-JDR/questmaster/commit/efe457fc3dcb33064ca876f3636bef7a3fe36838))
* **admin:** manage messages and channels in admin ([8b58285](https://github.com/Club-JDR/questmaster/commit/8b58285edee56c728c4bd01ad9b5d8dfea486a28))
* **admin:** manage user trophies from the user page ([5c19a4e](https://github.com/Club-JDR/questmaster/commit/5c19a4e29e67c7c3116ae9135493956ef2b77219))
* **admin:** replace Flask-Admin with custom DaisyUI admin blueprint ([bbdb981](https://github.com/Club-JDR/questmaster/commit/bbdb981d774e1120e651a9b70b1421830b4b9ff3))
* **api:** add game CRUD endpoints with Marshmallow validation ([b02a36e](https://github.com/Club-JDR/questmaster/commit/b02a36e35b77a2e694913b9c51331a35bce5a10f))
* **config:** allow DB overrides for operational Discord settings ([af56068](https://github.com/Club-JDR/questmaster/commit/af560687c7addcbb3042ffc1ee764aa1e627e725))
* **ui:** add image URL validation with error feedback in game form ([3ba7542](https://github.com/Club-JDR/questmaster/commit/3ba75425ba70bd583cb08630620b110ab4af93ef))
* **ui:** display sessions in reverse chronological order on game details page ([91fd9cb](https://github.com/Club-JDR/questmaster/commit/91fd9cb15eaefd359a37180725ef6d7c4ca24dbf))
* **ui:** show next upcoming session date on game card, falling back to most recent past or game date ([f7c187f](https://github.com/Club-JDR/questmaster/commit/f7c187f0d6d7cfcde2acc83244afd7eebc234605))


### Bug Fixes

* **demo:** use ISO-string dates in fake games to match serialized shape ([7e8ef70](https://github.com/Club-JDR/questmaster/commit/7e8ef70ef8622b7ca7963aafa5aeae5e06cab33c))
* **deps:** update dependency beautifulsoup4 to v4.15.0 ([6ae044f](https://github.com/Club-JDR/questmaster/commit/6ae044f36715fe1318ea79b82b99d22100a17ddd))
* **deps:** update dependency marshmallow to v4.3.0 ([#174](https://github.com/Club-JDR/questmaster/issues/174)) ([1f2cebf](https://github.com/Club-JDR/questmaster/commit/1f2cebfe4f3027e78653d6cd76a139ebe089b473))
* **deps:** update dependency pydoclint to v0.8.6 ([#142](https://github.com/Club-JDR/questmaster/issues/142)) ([879deec](https://github.com/Club-JDR/questmaster/commit/879deec2f0f62a1e634aa26bda11204266f02cbf))
* **deps:** update dependency pytest to v9.1.1 ([fc40af7](https://github.com/Club-JDR/questmaster/commit/fc40af7d8ea36787d02ba871b571c32497b470ca))
* **deps:** update dependency theme-change to v3 ([#168](https://github.com/Club-JDR/questmaster/issues/168)) ([b9f4bef](https://github.com/Club-JDR/questmaster/commit/b9f4befeb3a68cdce16b56a0e8e794f5a5bfc5fd))
* **sonar:** sanitize logged trophy names and associate form inputs with labels ([#176](https://github.com/Club-JDR/questmaster/issues/176)) ([794d69f](https://github.com/Club-JDR/questmaster/commit/794d69f0b7a89c489312f6d6283f559b6a4371f4))
* **templates:** return datetime from now() global so session sort works ([7e8ef70](https://github.com/Club-JDR/questmaster/commit/7e8ef70ef8622b7ca7963aafa5aeae5e06cab33c))

## [1.5.1](https://github.com/Club-JDR/questmaster/compare/v1.5.0...v1.5.1) (2026-05-30)


### Bug Fixes

* **game:** improve game_event log messages for status transitions ([627e8ff](https://github.com/Club-JDR/questmaster/commit/627e8ff8fe8da01439f1e3330b27da2b3b6e2fba))
* **game:** prevent double trophy award on duplicate archive requests ([f6e3f7c](https://github.com/Club-JDR/questmaster/commit/f6e3f7c80d1b826a2b951aff9251d9eaaf804653))

## [1.5.0](https://github.com/Club-JDR/questmaster/compare/v1.4.1...v1.5.0) (2026-05-29)


### Features

* **mobile:** carousel dots and swipe hint on cards pages ([be56e5e](https://github.com/Club-JDR/questmaster/commit/be56e5ec72612ce705de101b8b1426f6bb27e07c))
* **mobile:** swipe carousel for game cards ([29fd148](https://github.com/Club-JDR/questmaster/commit/29fd1485e9845ac3a86cf676ce1a435666e88dd9))
* **ui:** show latest session date on game card when more recent than game date ([26b8b2d](https://github.com/Club-JDR/questmaster/commit/26b8b2dbb0d4fe19cd1ac68f249523622f4722c8))
* **ui:** smooth card refresh with skeleton loading state ([5a6b92e](https://github.com/Club-JDR/questmaster/commit/5a6b92ef6bb9aa82ccd90cce8443e84053a109c5))
* **ui:** smooth fade transition on game card refresh ([dcacdc1](https://github.com/Club-JDR/questmaster/commit/dcacdc1dc939b455d77424348af4eb405b130310))
* **ui:** type-based card border color + status ribbon for non-open games ([bb284ec](https://github.com/Club-JDR/questmaster/commit/bb284ec8b40e5ebe0e01547f0a8119ac15a5ae27))


### Bug Fixes

* **deps:** update dependency redis to v8 ([0df3979](https://github.com/Club-JDR/questmaster/commit/0df3979cf2e94e4b52f99d6bbfc40e96656529b7))
* **templates:** compute per-session duration via duration_hours filter, handles serialized ISO strings ([3caf371](https://github.com/Club-JDR/questmaster/commit/3caf3719f57e77bf82a2a3dec9792198f9aac1d1))
* **tests:** use /annonces/cards/ endpoint for card-content assertions ([d15f86f](https://github.com/Club-JDR/questmaster/commit/d15f86f1f288a6ef579775e9fe85b585046fd753))
* **theme:** fix FOUC with inline script, wire theme-change to toggle for persistence ([9ae113f](https://github.com/Club-JDR/questmaster/commit/9ae113f9c7ee336941acef9d5e4ee686b5dcdd70))
* **theme:** respect OS dark mode preference when no theme is stored in localStorage ([52289b6](https://github.com/Club-JDR/questmaster/commit/52289b61910a9aa99a3f5c6a12db55434f94fc0a))
* **ui:** hardcode navbar color to be consistent across themes ([3bf4dfa](https://github.com/Club-JDR/questmaster/commit/3bf4dfa081496b04dcd590efe842393660ee0e71))
* **ui:** improve game card title legibility ([64d5ae2](https://github.com/Club-JDR/questmaster/commit/64d5ae26b0d8d1302d648d13e8fe3b9bef76ad53))
* **ui:** make draft/save button always visible with btn-outline ([6da9bf2](https://github.com/Club-JDR/questmaster/commit/6da9bf2005e4fdc35644200c546b4902a1af1994))

## [1.4.1](https://github.com/Club-JDR/questmaster/compare/v1.4.0...v1.4.1) (2026-05-27)


### Bug Fixes

* **css:** match DaisyUI 5.5 :is() specificity in theme overrides ([48dd9cd](https://github.com/Club-JDR/questmaster/commit/48dd9cd24ea1e48370a518d04b29cfaefe4f8e1c))
* increase ambience icon size ([51c0ebf](https://github.com/Club-JDR/questmaster/commit/51c0ebfa87a9279a0a289be6601f6741b844d789))
* **stats:** stabilize cache key for monthly stats ([2c8a6d5](https://github.com/Club-JDR/questmaster/commit/2c8a6d5e316e98875de650a4811fb41f0f2f7069))
* **templates:** replace details/summary with daisyui collapse to prevent dropdown handler interference ([4158d07](https://github.com/Club-JDR/questmaster/commit/4158d071e2fb8d1aae2ee86ff196090fec982115))
* **templates:** show "joueur·euse" label for register/unregister events instead of "par" ([7e41316](https://github.com/Club-JDR/questmaster/commit/7e41316496b08b057045bdcde946b99f2dec2936))

## [1.4.0](https://github.com/Club-JDR/questmaster/compare/v1.3.0...v1.4.0) (2026-05-27)


### Features

* **add-session:** Pre-fill add-session modal based on game frequency, fall back to game date if future, else today at game hour ([c67ab69](https://github.com/Club-JDR/questmaster/commit/c67ab693eeb7bd406985c016e6ac60e8132990db))
* **api:** add foundation + read-only endpoints ([cf47afb](https://github.com/Club-JDR/questmaster/commit/cf47afb5eab77392f45ee1bb592f4b8e14b1daef))
* **api:** session-cookie auth fallback + browser API client + /users/me/games endpoints ([da9c56b](https://github.com/Club-JDR/questmaster/commit/da9c56bf72e1c9e803265f60fbf4d5eb55f554d9))
* bundle FullCalendar via npm instead of CDN ([0e57b23](https://github.com/Club-JDR/questmaster/commit/0e57b2368406a8222931e81b48b13acd1977fbd9))
* **game-details:** add session count warnings in archive modal ([c5dc7aa](https://github.com/Club-JDR/questmaster/commit/c5dc7aa0c6064ad44db9c7eab2a8ce3626a96892))
* **game-details:** add session nudge for GMs on in-progress campaigns ([90709bf](https://github.com/Club-JDR/questmaster/commit/90709bf0a2ec089af4cab81b0ca6da5bbebe180e))
* **game-form:** pre-fill date to today 20:30 ([5a4c6cd](https://github.com/Club-JDR/questmaster/commit/5a4c6cd98b8ce39043ba7d352e8cd842aca63473))
* migration from bootstrap to daisyui ([6261a21](https://github.com/Club-JDR/questmaster/commit/6261a2156f89c7b393254cd82911aeec75c11acb))
* remove calendar intermediate modal, open picker directly on button click ([a9f1e89](https://github.com/Club-JDR/questmaster/commit/a9f1e89d02f919c2887d0c263979408877e9ad57))
* update introjs to new daisyui ([42ef826](https://github.com/Club-JDR/questmaster/commit/42ef826f3f83ef7ecc1225a35f591b41e8656b92))


### Bug Fixes

* add explicit HTTP methods to demo routes ([4b9fcbf](https://github.com/Club-JDR/questmaster/commit/4b9fcbf4dadf1340c888472e1ad670b27267309a))
* address Sonar findings in routes, pip installs, and api auth ([80185af](https://github.com/Club-JDR/questmaster/commit/80185afdc2c7f05a2e4aaa048be660c1fffa1a7e))
* adress Sonar findings in fullcalendar code ([a17f8fa](https://github.com/Club-JDR/questmaster/commit/a17f8faf8cd819fc70da384316aa94a178dda59c))
* **ci:** copy built frontend assets before running tests ([9fad823](https://github.com/Club-JDR/questmaster/commit/9fad823571fc4fc7e9e76e2498b6e1212ba21e0d))
* **ci:** fix python version in black and set sonar host url ([45d930d](https://github.com/Club-JDR/questmaster/commit/45d930de04a764b2ea902f3dc8655a55f85d8a9b))
* **ci:** use tar pipe to avoid 555-permission error when extracting dist assets ([a9e18c9](https://github.com/Club-JDR/questmaster/commit/a9e18c998f4de4554a4042235de1bc6139e8c209))
* **client:** replace unused loop variable with _ ([3e88ae4](https://github.com/Club-JDR/questmaster/commit/3e88ae48b7bedee3c73fda134cb695deb11c749f))
* **demo:** show nav buttons on all steps and fix dropdown timing on click ([a0298d2](https://github.com/Club-JDR/questmaster/commit/a0298d283aa17c770ec75ce5fc5d07c00fb336df))
* **deps:** add missing requests dependency required by Authlib flask client ([75ac4f7](https://github.com/Club-JDR/questmaster/commit/75ac4f7e1b27f0d57493267406d72cc0add78e83))
* **deps:** update dependency isort to v8 ([24a074b](https://github.com/Club-JDR/questmaster/commit/24a074b32ecddfcc8a3f2f7bc5adcbd54ada48c5))
* **deps:** update dependency python-dotenv to v1.2.2 ([6e62d00](https://github.com/Club-JDR/questmaster/commit/6e62d009a65bf3005f9c7d1b8cebc8186ed4f4f2))
* **deps:** update dependency werkzeug to v3.1.8 ([83e4bb0](https://github.com/Club-JDR/questmaster/commit/83e4bb0855f4a47e2941d56611132fa8d2c103e8))
* **docker:** add --no-emit-project to app-test uv export ([7a69ab7](https://github.com/Club-JDR/questmaster/commit/7a69ab7142799a5e4f6aab16d77634d9f468c92f))
* **docker:** copy templates into frontend builder for Tailwind class scanning ([4181e64](https://github.com/Club-JDR/questmaster/commit/4181e640ea9fb3bb5fe6458e1af1608a1e3914e5))
* **docker:** set TZ env var to resolve tzlocal warning in container ([e7502cc](https://github.com/Club-JDR/questmaster/commit/e7502cc10cac7cd1e2fb3f9524ac9169120f4b7c))
* **game:** regenerate slug when renaming a draft game ([b8fcdf3](https://github.com/Club-JDR/questmaster/commit/b8fcdf3b4eb8567be4bf6d698a2ee0c19e153c75))
* **sessions:** use human-readable datetime format in session notifications ([b1512bf](https://github.com/Club-JDR/questmaster/commit/b1512bf357fba053934dc588f1059b9cc9b622eb))
* **templates:** fallback to placeholder on broken game image URLs ([ce8d994](https://github.com/Club-JDR/questmaster/commit/ce8d99477610886d268b06a0f671afc39c50cf6d))
* **tests:** align session date assertions with data-* attribute format ([c074cf9](https://github.com/Club-JDR/questmaster/commit/c074cf9de4591bb2fa971a446c5faa816676761f))
* **tests:** align test expectations with DaisyUI template and model changes ([5673047](https://github.com/Club-JDR/questmaster/commit/567304771e5ef27e160b9061599e8c1774890152))
* **ui:** accessibility, perf and consistency improvements ([3e0d9ea](https://github.com/Club-JDR/questmaster/commit/3e0d9ea692c43b7d9f0e3886d259a43a25c16008))

## [1.3.0](https://github.com/Club-JDR/questmaster/compare/1.2.0...v1.3.0) (2026-02-18)


### Features

* add stable Discord username for slug generation ([b1262e9](https://github.com/Club-JDR/questmaster/commit/b1262e9503ed3ba2c71183d41ffd5694497cab4c))
* add user attribution to game events ([da0452f](https://github.com/Club-JDR/questmaster/commit/da0452f54c7022bc58a427d130d5e38850616baa))
* pin gm instructions msg in game channel ([2517301](https://github.com/Club-JDR/questmaster/commit/2517301083fbf4a42bfa6de88c15e49e65fb5df7))
* skip departed Discord users in scheduled profile refresh ([38b7558](https://github.com/Club-JDR/questmaster/commit/38b7558cf9cb425513f09522e770116d2caec467))


### Bug Fixes

* **deps:** update dependency flask to v3 ([aea6eae](https://github.com/Club-JDR/questmaster/commit/aea6eae44e8e1739018654a2cecbe997fd6f8682))
* **deps:** update dependency gunicorn to v25.1.0 ([bbe98b8](https://github.com/Club-JDR/questmaster/commit/bbe98b8cf73aff9a6dc413719bd73ca561b13de0))
* **deps:** update dependency isort to v7 ([241f71a](https://github.com/Club-JDR/questmaster/commit/241f71ab83245575b9a3e33eea132c5be873de2d))
* **deps:** update dependency psutil to v7 ([b1198ac](https://github.com/Club-JDR/questmaster/commit/b1198acd6145801c8486c82f3fc0f669876cc3ca))
* **deps:** update dependency pytest-cov to v7 ([6a4ae52](https://github.com/Club-JDR/questmaster/commit/6a4ae52e95f277d575d202848d506cabfddd7408))
* **deps:** update dependency tenacity to v9 ([0a22571](https://github.com/Club-JDR/questmaster/commit/0a2257131310a24fd12b387ade33d833c9ecd8f8))
* **deps:** upgrade to flask-admin 2.0.2 ([198ec08](https://github.com/Club-JDR/questmaster/commit/198ec0853de8b5093b9161f2fba604e312a1fa51))
* handle version correctly in /health/ ([2a80a2f](https://github.com/Club-JDR/questmaster/commit/2a80a2f3460e187093bd8b5a078e62805205e8f3))
* prevent data URI images from breaking Discord embeds ([db76b8b](https://github.com/Club-JDR/questmaster/commit/db76b8be26b76fa019964d82be82607ffcc25fce))
* remove gm name from calendar event ([b15c699](https://github.com/Club-JDR/questmaster/commit/b15c6991ce4472c61e63d33787128df55c99bdb2))
* **scheduler:** query user IDs before loading ORM objects to avoid init_on_load storm ([690fc07](https://github.com/Club-JDR/questmaster/commit/690fc07969a4ab8b056f48d37e57de640c318a4f))
* user trophies page should require login ([a0a012d](https://github.com/Club-JDR/questmaster/commit/a0a012d003424d063fa093bdc40494550d9e2745))


### Documentation

* add docs section and mkdocs to serve it ([03e5cbb](https://github.com/Club-JDR/questmaster/commit/03e5cbbc9de3997f3071637203bac2b16b2ec7aa))

## [1.2.0](https://github.com/Club-JDR/questmaster/compare/1.1.0...v1.2.0) (2026-02-12)


### Features

* Improve embeds ([ab922bb](https://github.com/Club-JDR/questmaster/commit/ab922bbdfe69eefdf80f03d02550cd4716d90bda))
* restructure and improve exceptions ([dcbafc5](https://github.com/Club-JDR/questmaster/commit/dcbafc52f7ffe22432e99b586396b75f905e2f18))
* restructure models and add serialization ([45fbc8a](https://github.com/Club-JDR/questmaster/commit/45fbc8a9e4c6c9c3e52ea937baaac28cf6c8e5d1))


### Bug Fixes

* **deps:** update dependency flake8 to v7.3.0 ([4cc0f5f](https://github.com/Club-JDR/questmaster/commit/4cc0f5fc9975e29fec8c2b7c0877573ee53380ab))
* **deps:** update dependency pytest to v9 ([7f15d5b](https://github.com/Club-JDR/questmaster/commit/7f15d5b68b14ea6f3b434bf3b3b7fde12c34d94e))
* lint migrations/env.py ([4e20ebd](https://github.com/Club-JDR/questmaster/commit/4e20ebd77df9306d1019bd40e31a71f2d36d8d80))
* session removal success message when failing ([ee5fc6e](https://github.com/Club-JDR/questmaster/commit/ee5fc6ee8ec5450f664a8717756290be55788019))
* set sonar Python version to 3.13 ([9c205bb](https://github.com/Club-JDR/questmaster/commit/9c205bbf1881adc01e423a3d344cd944d2579838))


### Documentation

* rewrite README ([39b2084](https://github.com/Club-JDR/questmaster/commit/39b208413e8a450ee51d4a40dbe36553c0071f81))
* update README ([fbbde6c](https://github.com/Club-JDR/questmaster/commit/fbbde6cb938791f01036568b6de1e8326a7faf20))
