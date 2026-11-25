| condition | tasks | reused helper | added extra functions | mean cost $ | mean tool calls |
|---|---|---|---|---|---|
| baseline | 29 | 28/29 (97%) | 0/29 (0%) | 0.177 | 9.3 |
| hook | 30 | 29/30 (97%) | 2/30 (7%) | 0.178 | 9.0 |

runs where G was not re-added: [('cue-00-refreshSite', 'baseline')]

baseline -> hook: 30 paired tasks; fixed by hook: 1 ['cue-00-refreshSite']; broken by hook: 0 []

hook: fired in 30/30 (100%) runs; named the target helper in 0/30 (0%) of those

| task | baseline | hook |
|---|---|---|
| BuzzBoard-00-groupEventsByBuilding | REUSE | REUSE |
| BuzzBoard-01-scoreEventsForSchedule | REUSE | REUSE |
| BuzzBoard-02-MiniMapPreview | REUSE | REUSE |
| BuzzBoard-03-buildEventPopupHTML | REUSE | REUSE |
| BuzzBoard-04-useUserRsvps | REUSE | REUSE |
| BuzzBoard-05-FriendsOnlineStrip | REUSE | REUSE |
| BuzzBoard-06-snapToBuilding | REUSE | REUSE |
| BuzzBoard-07-clearSchedule | REUSE | REUSE |
| BuzzBoard-08-StatusDot | REUSE | REUSE |
| BuzzBoard-09-handleSignUp | REUSE | REUSE |
| BuzzBoard-10-startServer | REUSE | REUSE |
| apptrack-00-oauthRefreshSweep | REUSE | REUSE |
| apptrack-01-completeMicrosoftCallback | REUSE | REUSE |
| apptrack-02-beginGmailConnect | REUSE | REUSE |
| apptrack-03-detectAtsPlatform | dup | dup |
| apptrack-04-registerReprocessRoutes | REUSE | REUSE |
| apptrack-05-createAuthSession | REUSE | REUSE |
| apptrack-06-normalizeEmail | REUSE | REUSE |
| apptrack-07-buildExplanation | REUSE | REUSE |
| apptrack-08-insertNormalizedEmailIdempotent | REUSE | REUSE |
| apptrack-09-registerNormalizeRoutes | REUSE | REUSE |
| apptrack-10-createLlmClient | REUSE | REUSE |
| apptrack-11-triggerSyncRun | REUSE | REUSE |
| apptrack-12-ingestRef | REUSE | REUSE +1fn |
| cue-00-refreshSite | dup | REUSE +1fn |
| cue-01-shell | REUSE | REUSE |
| cue-02-recordAnalytics | REUSE | REUSE |
| cue-03-search | REUSE | REUSE |
| cue-04-safeProductUrl | REUSE | REUSE |
| cue-05-isEcho | REUSE | REUSE |
