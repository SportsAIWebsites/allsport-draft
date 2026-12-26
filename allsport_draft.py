"""All-Sport Fantasy Redraft — six sports, one combined draft board.

Snake draft, 8 teams (You, Bruner, + 6 bots), 12 rounds (96 picks). No
position requirements — pure best-player-available across NFL, MLB, NHL,
NBA, college basketball (CBB), and college football (CFB).

Each sport scores its own players with a sport-appropriate formula, then
those raw scores are z-score normalized *within* that sport's pool and
mapped onto a shared 0-100 "draft_value" scale. That's what makes an
elite NHL goalie and an elite NFL receiver comparable on one board — raw
skill numbers don't mean the same thing across sports, but "this player
is 1.5 standard deviations above their sport's own average" does.

Run: python3 allsport_draft.py
"""

from __future__ import annotations

import random
import re
import sys
from dataclasses import dataclass, field

from nba_redraft import PLAYERS_RAW as NBA_PLAYERS_RAW


# ---------------------------------------------------------------------------
# Player model
# ---------------------------------------------------------------------------


COLLEGE_SPORTS = {"CBB", "CFB"}

# Injury/availability overlay, keyed by player name. Values are one of
# "Q", "D", "IR", "IL", "OUT". Maintained by a nightly status-check job;
# players who have left their league entirely are removed from the
# relevant *_RAW list instead of tagged here.
PLAYER_STATUS: dict[str, str] = {
    # Updated 2026-12-26 (prior run was 2026-12-25). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 28 existing tags plus a top-20/28 spot check per sport across all
    # six leagues (six parallel research passes, one per sport). One new
    # tag tonight: Tyran Stokes (CBB, Kansas SF) — flagged for weeks as a
    # recurring-knee-soreness watch, now confirmed as an actual DNP pattern
    # (held out of games Nov 30 and Dec 22 specifically for knee soreness
    # per coach Bill Self), tagged Q. No pool removals tonight — Avery
    # Johnson (CFB) confirmed entering the transfer portal (not the NFL
    # draft) stays in the pool with his existing OUT tag, same handling as
    # the prior run (continuing his college career elsewhere, not leaving
    # football). Every other existing tag re-confirmed accurate with no
    # change in underlying status: Tyreek Hill, Jayden Higgins, Ricky
    # Pearsall, De'Von Achane, Jaxson Dart, Puka Nacua (NFL IR/OUT),
    # Spencer Strider, Nick Kurtz (MLB IL, offseason), Jimmy Butler,
    # Shaedon Sharpe, Anthony Edwards, Kawhi Leonard, Paolo Banchero, Chet
    # Holmgren, Cade Cunningham, Jalen Johnson, Tyrese Haliburton (NBA —
    # Jalen Johnson's 10-14 day re-eval window now lands right around
    # today but no confirmed return found yet, highest-priority re-check
    # next run), JT Toppin, Donnie Freeman (CBB), Julian Sayin, Dante
    # Moore, Duce Robinson, Kewan Lacy, KJ Duff (CFB), Mikko Rantanen,
    # Ilya Sorokin (NHL — unchanged), and Andrei Vasilevskiy (NHL — one
    # ambiguous Dec 22 item hints he may be nearing a return, not confirmed
    # enough to clear tonight, re-check next run).
    #
    # ---- prior run's log below ----
    #
    # Updated 2026-12-25 (prior run was 2026-12-24). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 26 existing tags plus a top-20/30 spot check per sport across all
    # six leagues (six parallel research passes, one per sport). Two new
    # tags tonight, both NHL goalies previously flagged as "exited games
    # with undisclosed injuries, not yet confirmed enough to tag" in the
    # prior run: Ilya Sorokin (Islanders) confirmed day-to-day with a
    # lower-body injury since Dec 20 (Varlamov starting in his place) and
    # Andrei Vasilevskiy (Lightning) confirmed day-to-day with an
    # upper-body injury, having missed 3 straight games since Dec 15 and
    # questionable for the next one — both tagged Q. The third player from
    # that same watch list, Kyle Connor (NHL), resolved clean: he returned
    # to the lineup and needs no tag. No pool removals tonight — no player
    # was found to have left their league entirely. Every pre-existing tag
    # re-confirmed accurate with no change in underlying status: Tyreek
    # Hill (still suspended rest of season, unsigned FA), Jayden Higgins,
    # Ricky Pearsall, De'Von Achane, Jaxson Dart, Puka Nacua (all NFL IR),
    # Spencer Strider, Nick Kurtz (MLB IL, offseason, no new recovery news),
    # Jimmy Butler, Shaedon Sharpe, Anthony Edwards, Kawhi Leonard, Paolo
    # Banchero, Chet Holmgren, Tyrese Haliburton (NBA — unchanged, though
    # Jalen Johnson and Cade Cunningham both look close to an imminent
    # return per practice/matchup signals, not yet confirmed enough to
    # clear tonight), JT Toppin, Donnie Freeman (CBB), Julian Sayin, Dante
    # Moore, Duce Robinson, Avery Johnson, Kewan Lacy, KJ Duff (CFB), and
    # Mikko Rantanen (NHL, still no firm return timetable since the Dec 20
    # IR placement). Also spot-checked: Tyran Stokes (CBB) has a recurring
    # knee-soreness concern per his coach through mid-December but nothing
    # confirmed enough to re-add a Q tag tonight — worth a look next run.
    #
    # ---- prior run's log below ----
    #
    # Updated 2026-12-24 (prior run was 2026-12-23). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 26 existing tags plus a top-20/30 spot check per sport across all
    # six leagues (six parallel research passes, one per sport). No tag
    # changes tonight — every existing tag (Tyreek Hill, Jayden Higgins,
    # Spencer Strider, Nick Kurtz, Jimmy Butler, JT Toppin, Donnie Freeman,
    # Julian Sayin, Ricky Pearsall, Shaedon Sharpe, Dante Moore, De'Von
    # Achane, Jaxson Dart, Duce Robinson, Avery Johnson, Anthony Edwards,
    # Kewan Lacy, Kawhi Leonard, Paolo Banchero, Chet Holmgren, Puka Nacua,
    # KJ Duff, Cade Cunningham, Mikko Rantanen, Jalen Johnson, Tyrese
    # Haliburton) re-confirmed accurate with no change in underlying status.
    # One pool removal: Ryan Williams (CFB, Alabama WR) declared for the
    # 2027 NFL Draft on Dec 14 and is skipping Alabama's bowl game — left
    # college football entirely (now going by Ryan Coleman-Williams per
    # multiple outlets), removed from CFB_RAW per the same handling as
    # Chris Paul/Kopitar/Clase. Notable non-tag context gathered tonight:
    # Kawhi Leonard (NBA) had arthroscopic knee surgery Dec 17, Raptors now
    # say ~2 more months, next update after the Feb All-Star break — still
    # tagged OUT, just a longer timeline than previously known; Julian
    # Sayin (CFB) confirmed returning to Ohio State for 2027 (no portal/
    # draft declaration), and Ohio State voluntarily opted out of its own
    # bowl game entirely (Dec 4), so he has no remaining 2026 games either
    # way; Avery Johnson (CFB) announced Dec 13 he will enter the transfer
    # portal after K-State rather than return for a 5th season — continuing
    # his college career elsewhere, not declaring for the draft, so he
    # stays in the pool with his existing OUT tag (season already over for
    # him regardless of destination). Three NHL players left games with
    # undisclosed injuries right at the edge of this check window and
    # aren't yet confirmed enough to tag — re-check next run: Kyle Connor
    # (Jets, exited Dec 21 vs. Dallas), Ilya Sorokin (Islanders, exited
    # Dec 20 vs. Rangers), Andrei Vasilevskiy (Lightning, left early Dec 15,
    # sat out Dec 17). Still mid-resolution from prior runs, re-check next
    # run rather than guess: Chet Holmgren (NBA) — 8-10 week timeline now
    # running past Dec 24, Thunder's Dec 29 home game vs. Bucks floated as
    # a plausible activation point but not yet confirmed; Cade Cunningham
    # (NBA) — spotted at practice Dec 18 but tendinopathy still fluctuating
    # day-to-day, next team update expected ~Dec 25; Jalen Johnson (NBA) —
    # unconfirmed internal target of Dec 26 vs. Charlotte; Anthony Edwards
    # (NBA) — no reporting newer than the Nov 20 "no clue" update despite
    # the original ~2-month target landing right around now; Jimmy Butler
    # (NBA) — Warriors still say no formal timeline update until January,
    # ESPN/Shams reports diverge between a Jan-Feb return and "before the
    # Feb 12 trade deadline"; Mikko Rantanen (NHL) — still no return
    # timetable since the Dec 20 IR placement; JT Toppin (CBB) — Dec 22
    # reporting says his return has been pushed back further, now possibly
    # into conference play, still no season debut; Kewan Lacy (CFB) — per a
    # Dec report still only "weighing" the 2027 draft vs. the transfer
    # portal, no decision made yet; Jeremiah Smith (CFB) — still has not
    # formally declared for the NFL draft despite Ohio State's bowl opt-out
    # citing players like him preparing for it, left untagged pending an
    # actual declaration; Mike Evans (NFL, 49ers WR) — still described as
    # tendinitis (not a tear) managed week-to-week, no confirmed Dec update
    # beyond Nov 17, left untagged, not confident enough to tag.
    #
    # Updated 2026-12-23 (prior run was 2026-12-22). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 25 existing tags plus a top-20/30 spot check per sport across all
    # six leagues. One change tonight: Tyrese Haliburton (NBA, Pacers PG) —
    # added back as OUT after re-aggravating the same left hamstring Dec 16
    # vs. Golden State, just 10 games after returning Dec 1 from an earlier
    # 16-game absence with that injury; per Shams Charania/ESPN and NBA.com
    # he's out for an extended period, re-evaluated in ~3 weeks, no firm
    # return date yet. No other changes — every other existing tag
    # re-confirmed accurate with no change in underlying status (Tyreek
    # Hill, Jayden Higgins, Ricky Pearsall, De'Von Achane, Jaxson Dart, Puka
    # Nacua, Spencer Strider, Nick Kurtz, Jimmy Butler, JT Toppin, Donnie
    # Freeman, Julian Sayin, Dante Moore, Duce Robinson, Avery Johnson,
    # Anthony Edwards, Kewan Lacy, Kawhi Leonard, Paolo Banchero, Chet
    # Holmgren, KJ Duff, Cade Cunningham, Mikko Rantanen, Jalen Johnson). No
    # pool removals — no one confirmed to have left a league entirely.
    # Several cases remain mid-resolution, re-check next run rather than
    # guess: Kawhi Leonard (NBA) — recalled from a G League rehab
    # assignment but no confirmed box-score return yet; Chet Holmgren (NBA)
    # — 8-10 week timeline (from ~Oct 30) running to ~late Dec/early Jan,
    # still not activated; Cade Cunningham (NBA) — back at practice Dec 18
    # but not cleared for games, next team update expected ~Dec 25; Jalen
    # Johnson (NBA) — unconfirmed Dec 26 target return; Anthony Edwards
    # (NBA) and Paolo Banchero (NBA) — no reporting newer than late
    # November found; Jimmy Butler (NBA) — Warriors say no formal timeline
    # update until January; Mikko Rantanen (NHL) — still no return
    # timetable since the Dec 20 IR placement; JT Toppin (CBB) — still no
    # confirmed 2026-27 season debut as of a Dec 8 "not there yet" team
    # update, over 10 months post-ACL; Jeremiah Smith (CFB) — still has not
    # formally declared for the NFL draft or confirmed an Ohio State
    # return, left untagged pending an actual declaration. Also checked and
    # left untagged: Mike Evans (NFL, 49ers WR) has a lingering Achilles
    # tendinitis he's managing week-to-week (missed some practice time) but
    # was last confirmed active Week 14 (Dec 13) with no current OUT/Q
    # designation found — not confident enough to tag.
    #
    # Updated 2026-12-22 (prior run was 2026-12-21). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 27 existing tags plus a top-20/30 spot check per sport across all
    # six leagues (six parallel research passes, one per sport). Two clears
    # tonight, both confirmed by independent follow-up searches: (1) Kirill
    # Kaprizov (NHL, Wild LW) — activated off IR Saturday Dec 19 ahead of the
    # home game vs. Montreal, ending his lower-body-injury absence (Field
    # Level Media, The Hockey News, FantasyData); (2) Jalen Duren (NBA,
    # Pistons C) — returned to the starting lineup Wednesday Dec 16 vs.
    # Phoenix, just missed a double-double, ending a 23-game absence with
    # hamstring/ankle injuries (Roundtable, Yardbarker/AP, CBS Sports Fantasy,
    # YourValley.net/AP).
    # No other changes — every other existing tag (Tyreek Hill, Jayden
    # Higgins, Spencer Strider, Nick Kurtz, Jimmy Butler, JT Toppin, Donnie
    # Freeman, Julian Sayin, Ricky Pearsall, Shaedon Sharpe, Dante Moore,
    # De'Von Achane, Jaxson Dart, Duce Robinson, Avery Johnson, Anthony
    # Edwards, Kewan Lacy, Kawhi Leonard, Paolo Banchero, Chet Holmgren,
    # Puka Nacua, KJ Duff, Cade Cunningham, Mikko Rantanen, Jalen Johnson)
    # was re-confirmed accurate with no change in underlying status. Still
    # mid-resolution, re-check next run rather than guess: Mikko Rantanen
    # (NHL) — no reporting found past the Dec 20 IR placement, no return
    # timetable yet; Kawhi Leonard (NBA) — recalled from a G League
    # (Raptors 905) rehab assignment, one report has him hinting at a
    # Dec 26 return but no confirmed game action yet; Chet Holmgren (NBA) —
    # original 8-10 week timeline (from ~Oct 30) now lands ~Dec 25-Jan 9,
    # still not activated; Anthony Edwards (NBA) — no reporting past the
    # Nov 20 "no timetable" update; Paolo Banchero (NBA) — no update past
    # the Nov 29 "on schedule" note; Cade Cunningham (NBA) — returned to
    # practice per a Dec 18 report but not yet confirmed back in games,
    # still on a ~2-week re-eval runway; Jimmy Butler (NBA) — Warriors say
    # his return timeline won't be formally updated until January, cleared
    # for light on-court work with a G-League tune-up planned first, team
    # reportedly confident he's back before the Feb 12 trade deadline;
    # Jeremiah Smith (CFB) — still has not formally declared for the NFL
    # draft or confirmed an Ohio State return (Dec 8, "doesn't rule out" a
    # return), left untagged pending an actual declaration.
    #
    # Updated 2026-12-21 (prior run was 2026-12-20). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D). Re-verified
    # all 26 existing tags plus a top-20/30 spot check per sport across all
    # six leagues (six parallel research passes, one per sport). Three
    # changes tonight, all NHL/NBA: (1) Nathan MacKinnon (NHL, Avalanche C)
    # cleared — activated off IR and played vs. the Kraken Dec 20/21 after
    # missing 16 games, ahead of his original post-All-Star-break timeline
    # (TSN, ESPN, KFGO, The Hockey News); (2) Mikko Rantanen (NHL, Stars RW)
    # added as IR — placed on injured reserve Dec 20 with a "pretty
    # serious" hand injury after being struck by a teammate's shot in the
    # Dec 19 loss to Winnipeg, no return timetable given (ESPN, CBS Sports,
    # Daily Faceoff, Yahoo Sports, AP wire); (3) Jalen Johnson (NBA, Hawks
    # SF) added as OUT — left ankle sprain suffered ~Dec 13 vs. Portland,
    # Hawks said Dec 15 he'd be re-evaluated in 10-14 days (earliest return
    # ~Dec 24-28, so still out as of tonight) (TSN, AJC).
    # No other changes — every other existing tag (Tyreek Hill, Jayden
    # Higgins, Spencer Strider, Nick Kurtz, Jimmy Butler, JT Toppin, Donnie
    # Freeman, Julian Sayin, Ricky Pearsall, Shaedon Sharpe, Dante Moore,
    # De'Von Achane, Jaxson Dart, Duce Robinson, Avery Johnson, Jalen Duren,
    # Anthony Edwards, Kewan Lacy, Kawhi Leonard, Paolo Banchero, Chet
    # Holmgren, Puka Nacua, Kirill Kaprizov, KJ Duff, Cade Cunningham) was
    # re-confirmed accurate with no change in underlying status.
    # Still mid-resolution, re-check next run rather than guess: Kirill
    # Kaprizov (NHL) — "encouraging" per a Dec 17 report but no confirmed
    # return yet, still plausibly inside his 7-14 day (from Dec 12) window
    # through ~Dec 26; Jalen Duren (NBA) — "teased an imminent return" on
    # social Dec 15 after ~2 months out but no source confirms activation;
    # Kawhi Leonard (NBA) — recalled from a G League (Raptors 905) rehab
    # assignment ~Dec 11, individual workouts only as of Dec 15, still no
    # confirmed 2026-27 debut; Anthony Edwards (NBA) — most recent concrete
    # update is Nov 19-20 (no timetable), original ~late-Dec target has
    # arrived with no activation confirmed either way; Jeremiah Smith (CFB)
    # — still has not formally declared for the NFL draft or confirmed an
    # Ohio State return (Dec 8, "doesn't rule out" a return) despite Ohio
    # State's season being over; left untagged and in the pool pending an
    # actual declaration. Also resolved without a tag needed: Julian Sayin
    # (CFB) announced Dec 13-14 he's returning to Ohio State for 2027 —
    # confirms he's not leaving the program, OUT tag for the remainder of
    # 2026 stands; Trinidad Chambliss (CFB) had a halftime concussion
    # evaluation in the Dec 20 CFP opener vs. Tulane, cleared, and returned
    # for the third quarter — resolved same game, no tag; David Pastrnak
    # (NHL) had a second brief IR stint in early/mid-Dec but already
    # returned to the lineup Dec 17 vs. St. Louis, already untagged
    # correctly.
    #
    # Updated 2026-12-20 (prior run was 2026-12-17 — a 3-day gap). NFL, CFB,
    # NHL, NBA, and CBB seasons are all live (MLB in offseason, no MLB Q/D).
    # Re-verified all 27 existing tags plus a top-20/30 spot check per sport
    # across all six leagues. Two clears tonight, both NHL players confirmed
    # activated and playing again: (1) David Pastrnak (NHL, Bruins RW) —
    # activated off IR Dec 17 ahead of the Blues game and has been playing
    # since (leads the Bruins with 33 points in 27 games as of this check;
    # Daily Faceoff, Boston Globe); (2) Nikita Kucherov (NHL, Lightning RW)
    # — full participant at morning skate and expected back Dec 17 vs.
    # Calgary per the Lightning and NHL.com's own "returning to lineup"
    # report after a 7-game absence; no report of a setback since (NHL.com).
    # No other changes — every other existing tag (Tyreek Hill, Jayden
    # Higgins, Spencer Strider, Nick Kurtz, Jimmy Butler, JT Toppin, Donnie
    # Freeman, Julian Sayin, Ricky Pearsall, Shaedon Sharpe, Dante Moore,
    # De'Von Achane, Jaxson Dart, Duce Robinson, Avery Johnson, Jalen Duren,
    # Anthony Edwards, Kewan Lacy, Kawhi Leonard, Paolo Banchero, Chet
    # Holmgren, Puka Nacua, Nathan MacKinnon, Kirill Kaprizov, KJ Duff) was
    # re-confirmed accurate with no change in underlying status. Notably
    # still unconfirmed-back despite "imminent return" chatter: Jalen Duren
    # (NBA, teased a return on social Dec 15 but no official activation
    # found) and Kawhi Leonard (NBA, still no confirmed game action since
    # his early-Nov return-to-play process began — flagged for another
    # look next run). Nathan MacKinnon's timeline has shortened — Avalanche
    # coach Jared Bednar said (Dec 15) he's now tracking for a possible
    # Winter Classic (Dec 31) return, well ahead of the original
    # post-All-Star-break estimate — left as IR since he has not actually
    # played yet. Kirill Kaprizov's GM-given 7-14 day window (from Dec 12)
    # runs through ~Dec 26, so still within the expected IR window.
    # Checked but left alone (college football bowl season/CFP underway):
    # Jeremiah Smith (CFB) still has not formally declared for the NFL
    # draft or confirmed an Ohio State return ("we'll see," Dec 9) — a
    # bowl/CFP opt-out alone isn't a declaration, left untagged and in the
    # pool; Malachi Toney (CFB) already returned from his ankle injury and
    # played unrestricted in the ACC title game and tonight's CFP opener
    # vs. Texas Tech, correctly untagged; Trinidad Chambliss (CFB) had an
    # in-game concussion evaluation in today's CFP opener vs. Tulane but
    # was cleared and returned the same game, not a multi-game absence, no
    # tag applied.
    # Follow-up pass same night: added Cade Cunningham (NBA, Pistons PG) as
    # OUT — missed his 11th straight game Dec 18 vs. Cleveland with right
    # knee tendinopathy; the team's own medical update says he's responding
    # well to treatment but still ~2 weeks from being re-evaluated, no
    # activation (Pistons official release, Heavy.com, NBC Sports/Shams).
    #
    # Updated 2026-12-17 (prior run was 2026-12-16). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D; 2027 opening
    # day still March 24). Re-verified all 26 existing tags plus a
    # top-20/30 spot check per sport across all six leagues. Three changes
    # tonight: (1) Kirill Kaprizov (NHL, Wild LW) added as IR — placed on
    # injured reserve Dec 12 with a lower-body injury, GM Bill Guerin said
    # 7-14 days, missed games vs. Winnipeg (Dec 13) and Toronto (Dec 16)
    # (Daily Faceoff, The Hockey News, Yardbarker); (2) KJ Duff (CFB,
    # Rutgers WR) added as OUT — had season-ending high-ankle surgery
    # reported ~Nov 11, ruled out for the rest of Rutgers' season
    # (theScore, Heavy.com); missed in a prior run, not a new injury,
    # backfilled tonight; (3) Tyran Stokes (CBB) cleared — played a full,
    # unrestricted workload (21 pts) vs. Missouri on Dec 7 and has no
    # reported DNP or limitation since, after weeks of playing through a
    # knee/leg bone bruise (kctv5.com).
    # Flagged for a closer look next run rather than guessed at tonight:
    # Jeremiah Smith (CFB) — Ohio State's bowl opt-out is now confirmed
    # official (announced ~Dec 4), so his season with the Buckeyes is over,
    # but as of the latest reporting found he has NOT formally declared for
    # the 2027 NFL Draft or confirmed a return to Ohio State ("I'll have to
    # see," "we'll have to see the next couple of weeks" — Bleacher
    # Report, theScore); left untagged and in the pool pending a real
    # declaration — a team's bowl opt-out alone isn't a player health/
    # eligibility status; David Pastrnak (NHL) — was briefly activated off
    # IR Dec 5 (played 2 games) before going back on IR Dec 9, matching the
    # existing tag; no activation confirmed since; Nathan MacKinnon (NHL) —
    # full/ahead-of-schedule practice participation as of Dec 11-12 but
    # still no return date given; Nikita Kucherov (NHL) — absence has now
    # extended past 5 games with no IR placement or timeline from the
    # team; Jalen Duren (NBA) — was cleared for on-court activity and a
    # G-League rehab assignment (~Dec 11) but suffered an apparent ankle
    # setback during it and remains out; Kawhi Leonard (NBA) — individual
    # workouts and a G League Raptors 905 stint but still no 2026-27 debut;
    # Paolo Banchero, Chet Holmgren, Anthony Edwards, Jimmy Butler, Shaedon
    # Sharpe (all NBA) — unchanged, no activation found; JT Toppin (CBB) —
    # still no confirmed season debut per a Dec 8 report (coach
    # non-committal, "not there yet").
    #
    # Updated 2026-12-16 (prior run was 2026-12-15). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D; 2027 opening
    # day still March 24). Re-verified all 27 existing tags plus a
    # top-20/30 spot check per sport across all six leagues (NFL/MLB,
    # NHL/NBA, and CFB/CBB checked in parallel). Two changes tonight: (1)
    # Ahmad Hardy (CFB, Missouri RB) cleared — has been playing a regular,
    # ramping-up rotational role behind Jamal Roberts for 3+ weeks since his
    # Oct 31 season debut, no longer fits the "questionable to return from
    # gunshot wound" tag (KY3, Fox Sports, AP/NY1, SI Missouri); (2) Drew
    # Mestemaker (CFB, Oklahoma State QB) removed from CFB_RAW and
    # PLAYER_TEAM entirely — declared for the 2027 NFL Draft (Dec 12) and
    # is skipping the Pop-Tarts Bowl vs. Clemson, forgoing his remaining
    # college eligibility (Field Level Media, SI Oklahoma State, Heavy.com,
    # journalarta.com), same treatment as Trey'Dez Green/Chris Paul/Anze
    # Kopitar/Emmanuel Clase.
    # Flagged for a closer look next run rather than guessed at tonight:
    # Jeremiah Smith (CFB) — Ohio State is reportedly opting out of its bowl
    # and he's widely speculated to declare for the 2027 draft, but no
    # formal declaration by him or the school found yet, and one Dec 8
    # report says he "doesn't rule out" an Ohio State return; David
    # Pastrnak (NHL) — his latest IR stint's 7-day minimum has now elapsed,
    # no activation confirmed; Jalen Duren (NBA) — conflicting reports on
    # whether he's cleared for on-court activity or hit a fresh setback;
    # Kawhi Leonard (NBA) — himself says no return before Dec 26; Paolo
    # Banchero (NBA) — trending toward an imminent return per a Nov 29
    # update; Chet Holmgren (NBA) — his original 8-10 week timeline is
    # expiring right around now; JT Toppin (CBB) — still no confirmed
    # 2026-27 debut as of a Dec 8 report (coach non-committal); Nathan
    # MacKinnon and Nikita Kucherov (NHL) — unchanged, no fresher reporting
    # found either way.
    #
    # Updated 2026-12-15 (prior run was 2026-12-14). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D; 2027 opening
    # day still March 24). Re-verified all 27 existing tags plus a
    # top-20/30 spot check per sport across all six leagues. No tag changes
    # found tonight. One pool removal: Trey'Dez Green (CFB, LSU TE) declared
    # for the 2027 NFL Draft on Dec 11, forgoing his remaining college
    # eligibility and skipping LSU's bowl game and the rest of the season
    # (WAFB, Wikipedia, Yardbarker, BVM Sports) — removed from CFB_RAW and
    # PLAYER_TEAM entirely rather than tagged, since his college career is
    # over (same treatment as other full-league-departure cases).
    # Flagged for a closer look next run rather than guessed at tonight:
    # David Pastrnak (NHL) became IR-eligible again today (Dec 15) but no
    # activation confirmed yet; Nathan MacKinnon (NHL) had full practice
    # participation Dec 11-12 with no clearance/return date set; Nikita
    # Kucherov (NHL) still day-to-day, likely to miss a 5th straight game;
    # Kawhi Leonard (NBA) recalled from the Raptors' G League affiliate but
    # other reports say no return before Dec 26; Jalen Duren (NBA) reported
    # "expected to practice this week" after his ankle setback, not yet
    # confirmed back; Anthony Edwards, Paolo Banchero, Chet Holmgren, Jimmy
    # Butler, Shaedon Sharpe (all NBA) unchanged, no new activation found;
    # JT Toppin (CBB) season debut still unconfirmed per Dec 8 report
    # (coach non-committal); Tyran Stokes (CBB) still playing through knee
    # soreness, no clearance or worsening found; Ahmad Hardy (CFB) last
    # confirmed update Oct 27, no Nov/Dec reporting found either way. Quinn
    # Hughes (NHL, untagged) re-checked — the conflicting-injury search hit
    # is for a different Quinn Hughes (Minnesota Wild), confirmed noise,
    # left untagged.
    #
    # Updated 2026-12-14 (prior run was 2026-12-13). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D; 2027 opening
    # day still March 24). Re-verified all 27 existing tags plus a
    # top-20/30 spot check per sport across all six leagues (NFL/MLB,
    # NHL/NBA, and CFB/CBB checked in parallel). No tag changes and no pool
    # removals found tonight. One note-only update: Tyreek Hill (NFL) was
    # also suspended by the league for the rest of the 2026 season plus
    # the playoffs (personal conduct policy, announced Dec 9) on top of his
    # existing knee-injury absence — still OUT, just a fuller reason.
    # Flagged for a closer look next run rather than guessed at tonight:
    # David Pastrnak (NHL) first became IR-eligible again Dec 15, one day
    # after this run; Nathan MacKinnon (NHL) was seen skating/practicing
    # Dec 11 for the first time since his injury, no clearance confirmed
    # yet; Kawhi Leonard (NBA) was assigned to the Raptors' G League
    # affiliate Dec 9 as part of his return-to-play progression, not yet
    # activated; Jalen Duren (NBA) suffered a new ankle-sprain setback
    # during his hamstring rehab assignment, re-eval pushed to ~Dec 24;
    # Anthony Edwards (NBA) is close to his original ~late-Dec timeline
    # with no confirmed activation yet; JT Toppin (CBB) remains the
    # lowest-confidence "unchanged" — no 2026-27 season debut could be
    # confirmed via search, worth checking Texas Tech's box scores
    # directly next time. Also surfaced but deliberately left alone as
    # out of scope for this status-only job (roster/team metadata, not a
    # status tag): Donnie Freeman (CBB) appears to have transferred from
    # Syracuse to St. John's before this season per ESPN/NBC Sports/St.
    # John's official reporting — the OUT tag (season-ending Achilles,
    # confirmed by Rick Pitino) is still correct, but his team field may
    # be stale; worth a manual look. A low-confidence, likely-contaminated
    # search also suggested Quinn Hughes (NHL, untagged) might have an
    # undisclosed injury, but results conflicted on which team he's even
    # on, so no tag was added — re-check with a cleaner search next run.
    #
    # Updated 2026-12-13 (prior run was 2026-12-10). NFL, CFB, NHL, NBA, and
    # CBB seasons are all live (MLB in offseason, no MLB Q/D; 2027 opening
    # day confirmed March 24). Re-verified all existing tags plus a
    # top-20/30 spot check per sport across all six leagues. One change
    # found: David Pastrnak (NHL) added back as IR — placed on injured
    # reserve Dec 9 with a lower-body injury (Bruins recalled Alex Steeves
    # on an emergency basis), minimum 7-day NHL IR stint, no return
    # confirmed since (NHL.com, TSN, Daily Faceoff, Boston Globe/Boston.com,
    # Yardbarker). Everything else re-confirmed accurate or left unchanged
    # on insufficient confidence as of tonight — no pool removals found.
    # Still mid-resolution, re-check next run rather than guess: Kawhi
    # Leonard (NBA), Jalen Duren (NBA), Anthony Edwards (NBA), Paolo
    # Banchero (NBA), and Chet Holmgren (NBA) all still have no confirmed
    # activation/return date from available reporting; Nikita Kucherov
    # (NHL) and Tyran Stokes (CBB) remain day-to-day with no new timeline;
    # Ahmad Hardy (CFB) and JT Toppin (CBB) status unchanged, no new
    # reporting found.
    #
    # Updated 2026-12-10. NFL, CFB, NHL, NBA, and CBB seasons are all live
    # (MLB in offseason, no MLB Q/D). Re-verified all existing tags plus a
    # top-25/30 spot check per sport across all six leagues. One change:
    # Nathan MacKinnon (NHL) added as IR — lower-body injury from a Nov 12
    # cross-check vs. Ottawa, timeline extended to ~12 weeks after a
    # specialist visit (Nov 21 update), expected out until after the NHL
    # All-Star break (NHL.com, TSN, Daily Faceoff). Everything else
    # re-confirmed accurate or left unchanged on insufficient confidence.
    # No pool removals — no tagged player confirmed to have retired or
    # left their league entirely. CFB note: confirmed current 2026-27 CFP
    # field (Georgia, Utah, Notre Dame, Wake Forest byes; Texas, Tennessee,
    # Miami, BYU, Indiana, Texas Tech, Iowa, Boise State); Ohio State,
    # Oregon, and Ole Miss (home teams of three OUT-tagged players) are not
    # in this year's field, which doesn't change those tags since all
    # three are already out for the season regardless of bowl eligibility.
    #
    # Updated 2026-12-09. NFL, CFB, NHL, NBA, and CBB seasons are all live
    # (MLB in offseason, no MLB Q/D). Re-verified all existing tags plus a
    # top-25/30 spot check per sport across all six leagues. One change:
    # David Pastrnak (NHL) cleared — activated off IR Dec 5 and played vs.
    # Detroit (Daily Faceoff, Boston25News), ending his lower-body-injury
    # absence. Everything else re-confirmed accurate or left unchanged on
    # insufficient confidence (Hill, Higgins, Strider, Kurtz, Pearsall,
    # Achane, Dart, Nacua, Butler, Toppin, Freeman, Hardy, Sayin, Sharpe,
    # Duren, Edwards, Kewan Lacy, Kawhi Leonard, Banchero, Holmgren, Moore,
    # Robinson, Avery Johnson, Kucherov, Tyran Stokes all unchanged). No
    # pool removals — no tagged player confirmed to have retired or left
    # their league entirely.
    #
    # Updated 2026-12-07. NFL, CFB, NHL, NBA, and CBB seasons are all live
    # (MLB in offseason, no MLB Q/D; CFB conference title games played
    # Dec 5-6, CFP bracket set Dec 6, no new tag-worthy injuries found from
    # championship weekend). Re-verified all existing tags plus a top-25/30
    # spot check per sport across all six leagues. No tag changes found —
    # every existing Q/D/IR/IL/OUT tag re-confirmed accurate (Hill, Higgins,
    # Strider, Kurtz, Pearsall, Achane, Dart, Nacua, Butler, Toppin,
    # Freeman, Hardy, Sayin, Pearsall, Sharpe, Duren, Edwards, Kewan Lacy,
    # Kawhi Leonard, Banchero, Holmgren, Nacua, Pastrnak, Kucherov, Moore,
    # Robinson, Avery Johnson all unchanged; no new return-to-play or
    # season-ending news found for any). No pool removals — no tagged
    # player confirmed to have retired or left their league entirely.
    # Still mid-resolution/unclear from available reporting, re-check next
    # run: Kawhi Leonard (NBA) activation status still unclear; Jalen Duren
    # (NBA) and Anthony Edwards (NBA) no confirmed return date yet; Paolo
    # Banchero (NBA) and Chet Holmgren (NBA) nearing the end of their
    # original return windows but no activation confirmed; JT Toppin (CBB)
    # season debut still unconfirmed.
    # Separately, fixed a stale PLAYER_TEAM entry unrelated to the above:
    # Giannis Antetokounmpo was traded from the Bucks to the Heat (deal
    # agreed June 2026, since finalized); corrected MIL -> MIA.
    # Second pass same night: Tyran Stokes (CBB) added as Q — ongoing right
    # knee/leg bone bruise since Nov 18, missed the WVU semifinal (Nov 20)
    # and Northern Iowa (Nov 30) with knee soreness, played through pain in
    # other recent games, Kansas HC Bill Self uncertain on severity (KCTV5
    # Nov 18, Nov 30 reports).
    #
    # Updated 2026-12-06. NFL, CFB, NHL, NBA, and CBB seasons are all live
    # (MLB in offseason, no MLB Q/D). Re-verified all existing tags plus a
    # top-25/30 spot check per sport across all six leagues. Changes found:
    # Tyrese Haliburton (NBA) cleared — confirmed he returned Dec 1 and
    # played in the Pacers' 124-107 win over Cleveland (Spectrum News,
    # Bleacher Report, NBA.com), ending his 16-game hamstring absence.
    # Nikita Kucherov (NHL) added as Q — day-to-day with an undisclosed
    # lower-body injury, missed games vs. Montreal (Dec 3) and others since
    # leaving the Nov 28 game vs. Florida; no IR placement, no timeline yet
    # (NHL.com status reports Dec 2-3, Daily Faceoff).
    # Everything else re-confirmed accurate or left unchanged on
    # insufficient confidence as of tonight; no pool removals found. Still
    # mid-resolution, re-check next run rather than guess: Kawhi Leonard
    # (NBA) activation status still unclear from search (last confirmed
    # update Nov 24, re-eval due ~Dec 1, no confirmed game return since);
    # Jalen Duren (NBA) suffered a new ankle sprain Nov 30 during his
    # hamstring rehab, re-evaluated in another week, still OUT.
    #
    # Updated 2026-12-05. NFL, CFB, NHL, NBA, and CBB seasons are all live
    # (MLB in offseason, no MLB Q/D). Re-verified all existing tags plus a
    # top-25 spot check per sport across all six leagues. One change found:
    # David Pastrnak (NHL) added as IR — placed on injured reserve Nov 30
    # with a lower-body injury suffered Nov 27 vs. Toronto, no return
    # update yet (multiple sources: Daily Faceoff, Boston.com, RotoBaller).
    # Everything else re-confirmed accurate or left unchanged on
    # insufficient confidence as of tonight; no pool removals found. Still
    # mid-resolution, re-check next run rather than guess: Tyrese Haliburton
    # (NBA) reportedly returned Dec 1-2 vs. Cleveland but no box score
    # confirms it yet; Kawhi Leonard (NBA) and Jalen Duren (NBA) activation
    # status still unclear from search; Nikita Kucherov (NHL) left a Nov 28
    # game with an undisclosed injury, status murky.
    #
    # Updated 2026-12-04 (first run in 3 weeks; prior run was 2026-11-12,
    # so this pass covers a wider news gap than usual). NFL, CFB, NHL, NBA,
    # and CBB seasons are all live, so Q/D tags are valid for all five
    # (CFB regular season has ended but conference title/bowl/CFP games
    # remain, so Q/D still applies to CFB players on teams with games
    # left); MLB is in its offseason, so no MLB Q/D. Re-verified all
    # existing tags plus a top-20/30 spot check per sport across all six
    # leagues. Changes found: Aleksander Barkov (NHL) cleared — confirmed
    # he returned and scored in the Nov 25 win over Ottawa, ending his
    # ~7-week absence. Brandon Ingram (NBA) cleared — made his Clippers
    # debut Nov 23 vs. Houston. Puka Nacua (NFL) added as IR — suffered
    # MCL/PCL sprains + turf toe on the Rams' final offensive snap vs.
    # Washington (Nov 8), had knee surgery, multiple sources (ESPN, CBS
    # Sports, Bleacher Report) say he's out for the rest of the regular
    # season and likely the playoffs too (4-5 month recovery estimate).
    # Second pass same night: LJ Martin (CFB) cleared — ran for 116 yards
    # and a TD in BYU's Nov 28 regular-season-finale senior-day start vs.
    # Cincinnati, back to a full workload. Malachi Toney (CFB) cleared —
    # Miami HC Mario Cristobal confirmed him as a go for the Dec 5 ACC
    # title game vs. Wake Forest, on top of appearing in Nov 28 pregame
    # warmups.
    # Everything else re-confirmed accurate or left unchanged on
    # insufficient confidence as of tonight; no pool removals found.
    # Still mid-resolution, re-check next run rather than guess: Tyrese
    # Haliburton (NBA) was reported probable/set to return Dec 1-2 vs.
    # Cleveland after a 16-game absence but no box score confirms he
    # actually played; Kawhi Leonard's (NBA) current game-log is unclear
    # from search (noisy/conflicting team attribution); Jalen Duren (NBA)
    # was doing a G-League rehab assignment as of Nov 28 with "early
    # December" as the target, not yet confirmed activated.
    "Tyreek Hill": "OUT",         # NFL — unsigned FA recovering from knee reconstruction (no signing found); also suspended by the league for the rest of 2026 incl. playoffs (personal conduct policy, Dec 9) — can't practice/play until after Super Bowl LXI regardless of signing
    "Jayden Higgins": "IR",      # NFL — torn ACL, out for the season
    "Spencer Strider": "IL",     # MLB — right elbow inflammation since June, hasn't pitched since, locker reportedly cleared out at end of the Braves' season; no indication of a 2026 return
    "Nick Kurtz": "IL",          # MLB — 60-day IL for chronic thumb tear (PRP injection Aug 4), done for 2026
    "Jimmy Butler": "IR",        # NBA — torn ACL, will open 2026-27 season injured; return timeline reports diverge between Christmas and Feb 2027 (~1 year post-surgery)
    "JT Toppin": "OUT",          # CBB — ACL tear Feb 2026, Texas Tech has confirmed he will play in 2026-27 but still rehabbing as of late Oct per team reporting, no season debut confirmed yet
    "Donnie Freeman": "OUT",     # CBB — ruptured Achilles (offseason workout), out for 2026-27 season
    "Tyran Stokes": "Q",          # CBB — Kansas SF, bone bruise in right knee (MRI after Nov 17 vs. UNLV); played through soreness for a few weeks but held out of games Nov 30 and Dec 22 specifically for knee soreness per coach Bill Self — a confirmed recurring DNP pattern, not season-ending
    "Julian Sayin": "OUT",       # CFB — Ohio State QB, right shoulder injury vs. Indiana (Oct 17); Ryan Day called him out indefinitely with a plan in place in case he misses the rest of the season incl. postseason; true freshman Luke Fahey starting in his absence
    "Ricky Pearsall": "IR",      # NFL — PCL surgery, out for the season
    "Shaedon Sharpe": "IR",      # NBA — torn (lateral) meniscus in right knee, surgery late Aug 2026; ruled out ~6 months, targeting a late Feb/early Mar 2027 return, will miss start of 2026-27 season
    "Dante Moore": "OUT",        # CFB — Oregon QB, targeting-hit concussion vs. USC (Sep 26); Dan Lanning confirmed (~Oct 26-27) he will not return this season, now a scout-team QB; Raiola starting in his absence
    "De'Von Achane": "IR",       # NFL — torn ACL vs. Chiefs Sep 28, placed on IR, out for the rest of the 2026 season; a late-Nov update says Dolphins coach Hafley is optimistic heading into 2027, still plenty of rehab ahead
    "Jaxson Dart": "IR",         # NFL — left knee surgery (MCL/PCL/meniscus) after Week 3 MNF hit vs. Rams; out for the rest of the regular season, playoff return called ambitious
    "Duce Robinson": "OUT",       # CFB — Florida State WR, torn ACL in the Nov 1 loss to Clemson; AP source says season-ending knee surgery, out for the rest of 2026
    "Avery Johnson": "OUT",       # CFB — Kansas State QB, neck/shoulder injury; confirmed (Nov 18 report) sidelined for the remainder of the 2026 season after missing 5 straight games, eligible to return for a 5th season in 2027
    "Anthony Edwards": "OUT",    # NBA — Timberwolves, right knee arthroscopic "cleanup" procedure; as of a Nov 20 update he still has "no clue" on a return date, original target was up-to-two-months (~late Dec)
    "Kewan Lacy": "OUT",          # CFB — Ole Miss RB, dislocated (left) shoulder vs. Texas (Oct 25); multiple Nov reports now say he's done for the rest of the 2026 season, no return since
    "Kawhi Leonard": "OUT",       # NBA — now with the Raptors (Sept 15 trade for Brandon Ingram, PLAYER_TEAM corrected to TOR), left knee swelling since ~Oct 25-26; underwent arthroscopic knee surgery Dec 17 for the persistent swelling, Raptors said ~2 more months (could miss rest of Dec, all of Jan, much of Feb), next update expected after the All-Star break
    "Paolo Banchero": "OUT",      # NBA — Magic, low-grade right high ankle sprain suffered vs. Timberwolves ~Oct 24-25; as of a Nov 29 update he says he's "right on schedule" but still not yet activated
    "Chet Holmgren": "OUT",       # NBA — Thunder, small patellar tendon tear in his right knee first felt ~Oct 25 vs. Suns; team opted for biological treatment over surgery (announced Oct 30-31), 8-10 week timeline running to ~late Dec/early Jan, still out
    "Puka Nacua": "IR",           # NFL — Rams WR, MCL/PCL sprains + turf toe suffered on the final offensive snap vs. Washington (Nov 8); had knee surgery, multiple sources say he's out for the rest of the regular season and likely the playoffs too (4-5 month recovery estimate)
    "KJ Duff": "OUT",             # CFB — Rutgers WR, season-ending high-ankle surgery reported ~Nov 11, ruled out for the rest of Rutgers' 2026 season
    "Cade Cunningham": "OUT",      # NBA — Pistons PG, right knee tendinopathy; missed his 11th straight game Dec 18 vs. Cleveland, team's own medical update says he's still ~2 weeks from being re-evaluated
    "Mikko Rantanen": "IR",       # NHL — Stars RW, placed on injured reserve Dec 20 with a hand injury after being struck by a teammate's shot vs. Winnipeg (Dec 19); no return timetable given
    "Jalen Johnson": "OUT",       # NBA — Hawks SF, left ankle sprain suffered ~Dec 13 vs. Portland; team said (Dec 15) he'd be re-evaluated in 10-14 days, earliest return ~Dec 24-28
    "Tyrese Haliburton": "OUT",   # NBA — Pacers PG, re-aggravated the same left hamstring Dec 16 vs. Golden State, 10 games after an earlier Dec 1 return from a 16-game absence with it; out for an extended period, re-evaluated in ~3 weeks, no firm return date
    "Ilya Sorokin": "Q",           # NHL — Islanders G, exited Dec 20 win over the Rangers in the 3rd period; team announced Dec 22 he's day-to-day with a lower-body injury, Varlamov starting in his place, no return date yet
    "Andrei Vasilevskiy": "Q",      # NHL — Lightning G, left the Dec 15 game vs. Pittsburgh after one period with an upper-body injury; has missed 3 straight games since, questionable for the next one, coach downplayed severity but no return date yet
}


# Real final-season standard-scoring fantasy point totals + games played,
# used to compute the "Value" column shown in the rankings list (a display
# stat, kept separate from draft_value which drives the actual combined
# sort order / Pos Rank). NFL 2025 coverage is comprehensive (QB/RB/WR/TE
# stat pages, FantasyPros standard PPR). MLB/NHL/NBA coverage is a real,
# verified anchor set for each sport's top players (StatMuse); players
# outside these anchors fall back to their draft_value in _assign_last_value
# below rather than a fabricated point total. CBB/CFB have no mainstream
# standard fantasy-point convention, so they always use that fallback.


LAST_SEASON_STATS: dict[str, tuple[float, int]] = {
    # NFL
    "Josh Allen": (374.5, 17),
    "Drake Maye": (359.9, 17),
    "Matthew Stafford": (358.3, 17),
    "Trevor Lawrence": (350.1, 17),
    "Caleb Williams": (325.3, 17),
    "Dak Prescott": (323.8, 17),
    "Bo Nix": (315.8, 17),
    "Jared Goff": (305.1, 17),
    "Jalen Hurts": (305.0, 16),
    "Justin Herbert": (299.8, 16),
    "Patrick Mahomes II": (296.7, 14),
    "Baker Mayfield": (282.9, 17),
    "Sam Darnold": (249.4, 17),
    "Jaxson Dart": (246.5, 14),
    "Jordan Love": (241.3, 15),
    "Jacoby Brissett": (235.4, 14),
    "Daniel Jones": (234.4, 13),
    "Aaron Rodgers": (234.2, 16),
    "Bryce Young": (229.0, 16),
    "Lamar Jackson": (221.8, 13),
    "C.J. Stroud": (216.7, 14),
    "Cam Ward": (193.7, 17),
    "Geno Smith": (190.9, 15),
    "Brock Purdy": (187.4, 9),
    "Tua Tagovailoa": (175.6, 14),
    "Tyler Shough": (164.0, 11),
    "Joe Flacco": (156.9, 13),
    "Justin Fields": (143.6, 9),
    "Joe Burrow": (139.4, 8),
    "J.J. McCarthy": (137.3, 10),
    "Mac Jones": (136.2, 11),
    "Marcus Mariota": (132.4, 12),
    "Michael Penix Jr.": (123.2, 9),
    "Jayden Daniels": (117.1, 7),
    "Kirk Cousins": (108.6, 10),
    "Spencer Rattler": (104.1, 9),
    "Shedeur Sanders": (95.0, 8),
    "Kyler Murray": (80.8, 5),
    "Carson Wentz": (75.3, 5),
    "Dillon Gabriel": (72.0, 10),
    "Davis Mills": (69.6, 6),
    "Tyrod Taylor": (64.4, 6),
    "Christian McCaffrey": (416.6, 17),
    "Bijan Robinson": (370.8, 17),
    "Jahmyr Gibbs": (366.9, 17),
    "Jonathan Taylor": (362.3, 17),
    "De'Von Achane": (322.8, 16),
    "James Cook III": (302.2, 17),
    "Chase Brown": (282.6, 17),
    "Derrick Henry": (279.5, 17),
    "Kyren Williams": (263.3, 17),
    "Travis Etienne Jr.": (253.9, 17),
    "Ashton Jeanty": (245.1, 17),
    "Javonte Williams": (242.8, 16),
    "Josh Jacobs": (237.1, 15),
    "Saquon Barkley": (232.3, 16),
    "D'Andre Swift": (228.6, 16),
    "Kenny Gainwell": (221.3, 17),
    "Jaylen Warren": (217.1, 16),
    "Rico Dowdle": (216.3, 17),
    "Breece Hall": (207.7, 16),
    "RJ Harvey": (206.6, 17),
    "TreVeyon Henderson": (206.2, 17),
    "Kenneth Walker III": (191.9, 17),
    "Tony Pollard": (185.8, 17),
    "Zach Charbonnet": (181.4, 16),
    "Rhamondre Stevenson": (178.8, 14),
    "Quinshon Judkins": (169.8, 14),
    "David Montgomery": (166.9, 17),
    "Tyrone Tracy Jr.": (160.8, 15),
    "Woody Marks": (151.1, 16),
    "Kyle Monangai": (146.7, 17),
    "Kareem Hunt": (145.4, 17),
    "Rachaad White": (143.0, 17),
    "Jacory Croskey-Merritt": (140.3, 17),
    "Bucky Irving": (138.5, 10),
    "Omarion Hampton": (135.7, 9),
    "Jordan Mason": (128.9, 16),
    "Cam Skattebo": (127.7, 8),
    "Chuba Hubbard": (125.4, 15),
    "Tyler Allgeier": (123.0, 17),
    "Blake Corum": (122.2, 17),
    "Aaron Jones Sr.": (118.7, 12),
    "J.K. Dobbins": (115.9, 10),
    "Tyjae Spears": (111.7, 13),
    "Alvin Kamara": (100.7, 11),
    "Isiah Pacheco": (87.3, 13),
    "Dylan Sampson": (87.6, 15),
    "Bhayshul Tuten": (88.6, 15),
    "Keaton Mitchell": (55.4, 13),
    "Brian Robinson Jr.": (62.5, 17),
    "Tank Bigsby": (53.8, 16),
    "Jaydon Blue": (20.4, 5),
    "Braelon Allen": (15.3, 4),
    "MarShawn Lloyd": (0.0, 1),
    "Nick Singleton": (0.0, 1),
    "Jerome Ford": (43.6, 13),
    "George Holani": (20.8, 10),
    "Sean Tucker": (91.4, 17),
    "Kaytron Allen": (0.0, 1),
    "Puka Nacua": (375.0, 16),
    "Jaxon Smith-Njigba": (359.9, 17),
    "Amon-Ra St. Brown": (324.0, 17),
    "Ja'Marr Chase": (313.6, 16),
    "George Pickens": (291.9, 17),
    "Chris Olave": (269.0, 16),
    "Zay Flowers": (243.3, 17),
    "Nico Collins": (226.2, 15),
    "Davante Adams": (222.9, 14),
    "Michael Wilson": (220.6, 17),
    "A.J. Brown": (220.3, 15),
    "Jameson Williams": (219.9, 17),
    "Courtland Sutton": (219.7, 17),
    "Wan'Dale Robinson": (217.9, 16),
    "Tee Higgins": (211.6, 15),
    "Tetairoa McMillan": (211.4, 17),
    "Stefon Diggs": (210.3, 17),
    "Michael Pittman Jr.": (202.4, 17),
    "Drake London": (201.9, 12),
    "DeVonta Smith": (201.8, 17),
    "Justin Jefferson": (201.5, 17),
    "CeeDee Lamb": (200.9, 14),
    "Emeka Egbuka": (195.7, 17),
    "Jaylen Waddle": (194.1, 16),
    "Deebo Samuel Sr.": (188.2, 16),
    "DK Metcalf": (187.2, 15),
    "Parker Washington": (184.7, 16),
    "Alec Pierce": (183.3, 15),
    "Keenan Allen": (182.7, 17),
    "Ladd McConkey": (180.9, 16),
    "Troy Franklin": (177.1, 17),
    "Jakobi Meyers": (175.8, 16),
    "Jauan Jennings": (173.3, 15),
    "Quentin Johnston": (171.2, 14),
    "DJ Moore": (170.2, 17),
    "Khalil Shakir": (166.4, 16),
    "Romeo Doubs": (165.4, 16),
    "Tre Tucker": (161.7, 17),
    "Rashee Rice": (150.1, 8),
    "Rome Odunze": (146.1, 12),
    "Brian Thomas Jr.": (138.8, 14),
    "Josh Downs": (136.4, 16),
    "Jordan Addison": (135.1, 14),
    "Christian Watson": (132.4, 10),
    "Jayden Higgins": (129.5, 17),
    "Luther Burden III": (127.9, 15),
    "Marvin Harrison Jr.": (127.8, 12),
    "Kayshon Boutte": (124.1, 14),
    "Jerry Jeudy": (120.7, 17),
    "Cooper Kupp": (117.3, 16),
    "Malik Washington": (116.7, 17),
    "Terry McLaurin": (114.2, 10),
    "Xavier Worthy": (109.9, 14),
    "Keon Coleman": (102.4, 13),
    "Jalen Nailor": (100.7, 17),
    "Garrett Wilson": (99.5, 7),
    "Marvin Mims Jr.": (93.0, 16),
    "Xavier Legette": (89.3, 15),
    "Ricky Pearsall": (88.6, 10),
    "Adonai Mitchell": (87.9, 16),
    "Mike Evans": (84.8, 8),
    "Chris Godwin Jr.": (83.0, 9),
    "Isaac TeSlaa": (75.9, 17),
    "Dontayvion Wicks": (75.8, 14),
    "Pat Bryant": (74.8, 15),
    "Tyler Lockett": (73.1, 17),
    "Matthew Golden": (70.0, 14),
    "Tre' Harris": (69.4, 17),
    "Jaylin Noel": (68.4, 17),
    "DeAndre Hopkins": (67.0, 17),
    "Travis Hunter": (63.8, 7),
    "Malik Nabers": (57.1, 4),
    "Rashod Bateman": (55.4, 13),
    "Tyreek Hill": (53.5, 4),
    "Christian Kirk": (57.9, 13),
    "Jayden Reed": (48.5, 7),
    "Calvin Ridley": (47.3, 7),
    "Jalen McMillan": (29.9, 4),
    "Elic Ayomanor": (116.5, 16),
    "Darnell Mooney": (82.3, 15),
    "Trey McBride": (315.9, 17),
    "Kyle Pitts Sr.": (210.8, 17),
    "Travis Kelce": (193.2, 17),
    "Tyler Warren": (188.5, 17),
    "Jake Ferguson": (188.1, 17),
    "Harold Fannin Jr.": (186.4, 16),
    "Dallas Goedert": (185.1, 15),
    "Juwan Johnson": (179.9, 17),
    "Hunter Henry": (178.8, 17),
    "Dalton Schultz": (177.7, 17),
    "Brock Bowers": (176.2, 12),
    "Colston Loveland": (165.1, 16),
    "George Kittle": (161.5, 11),
    "AJ Barner": (147.3, 17),
    "Oronde Gadsden II": (131.4, 15),
    "Mark Andrews": (131.0, 17),
    "Dalton Kincaid": (126.1, 12),
    "Chig Okonkwo": (124.0, 17),
    "Tucker Kraft": (117.2, 8),
    "T.J. Hockenson": (112.8, 15),
    "Sam LaPorta": (106.9, 9),
    "Dawson Knox": (103.7, 17),
    "Isaiah Likely": (61.7, 14),
    "Darren Waller": (88.7, 9),
    "Jonnu Smith": (85.2, 17),
    # MLB
    "Shohei Ohtani": (1990.4, 158),
    "Aaron Judge": (1802.0, 152),
    "Juan Soto": (1702.0, 160),
    "Kyle Schwarber": (1657.0, 162),
    "Cal Raleigh": (1661.0, 159),
    "Jose Ramirez": (1541.0, 158),
    "Francisco Lindor": (1526.0, 160),
    "Bobby Witt Jr.": (1515.0, 157),
    "Corbin Carroll": (1494.0, 143),
    "Geraldo Perdomo": (1489.0, 161),
    "Trevor Story": (1325.0, 157),
    "Garrett Crochet": (802.6, 32),
    "Tarik Skubal": (775.1, 31),
    "Paul Skenes": (704.4, 32),
    "Cristopher Sanchez": (688.4, 32),
    "Logan Webb": (668.6, 34),
    # NHL
    "Connor McDavid": (498.7, 82),
    "Nathan MacKinnon": (500.1, 80),
    "Macklin Celebrini": (448.4, 82),
    "Nikita Kucherov": (436.9, 76),
    "Jason Robertson": (403.5, 82),
    "David Pastrnak": (375.5, 77),
    "Evan Bouchard": (375.5, 82),
    "Kirill Kaprizov": (372.9, 78),
    "Alex DeBrincat": (374.2, 82),
    "Kyle Connor": (374.2, 82),
    "Matt Boldy": (374.5, 76),
    "Cole Caufield": (370.7, 81),
    "Tage Thompson": (364.9, 81),
    "Nick Suzuki": (354.5, 82),
    "Mark Scheifele": (354.5, 82),
    "Martin Necas": (354.8, 78),
    "Jack Eichel": (360.0, 74),
    "Zach Werenski": (362.2, 75),
    "Wyatt Johnston": (349.6, 82),
    "Jake Guentzel": (348.2, 81),
    "Leon Draisaitl": (332.4, 65),
    "Cale Makar": (336.5, 75),
    "Clayton Keller": (332.0, 82),
    "Filip Forsberg": (331.4, 82),
    "Cutter Gauthier": (333.4, 76),
    # NBA
    "Nikola Jokic": (4298.5, 65),
    "Luka Doncic": (3909.3, 64),
    "Jalen Johnson": (3685.5, 72),
    "Shai Gilgeous-Alexander": (3442.0, 68),
    "Tyrese Maxey": (3439.0, 70),
    "Victor Wembanyama": (3394.0, 64),
    "Scottie Barnes": (3352.0, 80),
    "Kevin Durant": (3363.0, 78),
    "Jamal Murray": (3374.0, 75),
    "Jaylen Brown": (3367.5, 71),
    "Cooper Flagg": (2800.5, 70),
}


PLAYER_TEAM: dict[str, str] = {
    # NFL
    "Jahmyr Gibbs": "DET",
    "Bijan Robinson": "ATL",
    "Ja'Marr Chase": "CIN",
    "Puka Nacua": "LAR",
    "Jaxon Smith-Njigba": "SEA",
    "Christian McCaffrey": "SF",
    "Amon-Ra St. Brown": "DET",
    "Jonathan Taylor": "IND",
    "Justin Jefferson": "MIN",
    "CeeDee Lamb": "DAL",
    "James Cook": "BUF",
    "Saquon Barkley": "PHI",
    "De'Von Achane": "MIA",
    "Drake London": "ATL",
    "Ashton Jeanty": "LV",
    "Nico Collins": "HOU",
    "Brock Bowers": "LV",
    "Derrick Henry": "BAL",
    "Kenneth Walker III": "KC",
    "Chase Brown": "CIN",
    "A.J. Brown": "PHI",
    "Malik Nabers": "NYG",
    "Rashee Rice": "KC",
    "George Pickens": "DAL",
    "Omarion Hampton": "LAC",
    "Trey McBride": "ARI",
    "Chris Olave": "NO",
    "Travis Etienne Jr.": "NO",
    "Kyren Williams": "LAR",
    "Josh Jacobs": "GB",
    "Josh Allen": "BUF",
    "Jeremiyah Love": "ARI",
    "Javonte Williams": "DAL",
    "Tetairoa Mcmillan": "CAR",
    "Colston Loveland": "CHI",
    "Tee Higgins": "CIN",
    "Breece Hall": "NYJ",
    "Zay Flowers": "BAL",
    "Ladd McConkey": "LAC",
    "DeVonta Smith": "PHI",
    "Bucky Irving": "TB",
    "Cam Skattebo": "NYG",
    "Jaylen Waddle": "DEN",
    "David Montgomery": "HOU",
    "D'Andre Swift": "CHI",
    "Lamar Jackson": "BAL",
    "Garrett Wilson": "NYJ",
    "Quinshon Judkins": "CLE",
    "Emeka Egbuka": "TB",
    "Mike Evans": "SF",
    "Bhayshul Tuten": "JAX",
    "TreVeyon Henderson": "NE",
    "Davante Adams": "LAR",
    "Jadarian Price": "SEA",
    "Terry McLaurin": "WAS",
    "Jameson Williams": "DET",
    "Tyler Warren": "IND",
    "Luther Burden III": "CHI",
    "Jayden Daniels": "WAS",
    "Carnell Tate": "TEN",
    "Christian Watson": "GB",
    "Rome Odunze": "CHI",
    "D.J. Moore": "BUF",
    "Joe Burrow": "CIN",
    "Jaylen Warren": "PIT",
    "Drake Maye": "NE",
    "Blake Corum": "LAR",
    "Brian Thomas Jr.": "JAX",
    "Parker Washington": "JAX",
    "Marvin Harrison Jr.": "ARI",
    "Tony Pollard": "TEN",
    "Harold Fannin": "CLE",
    "Rico Dowdle": "PIT",
    "DK Metcalf": "PIT",
    "Rhamondre Stevenson": "NE",
    "Jordan Addison": "MIN",
    "J.K. Dobbins": "DEN",
    "RJ Harvey": "DEN",
    "Jalen Hurts": "PHI",
    "Tucker Kraft": "GB",
    "Makai Lemon": "PHI",
    "Dak Prescott": "DAL",
    "Michael Wilson": "ARI",
    "Justin Herbert": "LAC",
    "Jonathon Brooks": "CAR",
    "Patrick Mahomes": "KC",
    "Kyle Monangai": "CHI",
    "Sam LaPorta": "DET",
    "Caleb Williams": "CHI",
    "Josh Downs": "IND",
    "Jayden Reed": "GB",
    "Courtland Sutton": "DEN",
    "Chris Godwin": "TB",
    "Chuba Hubbard": "CAR",
    "Kyle Pitts": "ATL",
    "Rachaad White": "WAS",
    "Aaron Jones": "MIN",
    "Jaxson Dart": "NYG",
    "Jakobi Meyers": "JAX",
    "Wan'Dale Robinson": "TEN",
    "Chris Rodriguez": "JAX",
    "Kenneth Gainwell": "TB",
    "Romeo Doubs": "NE",
    "Xavier Worthy": "KC",
    "Stefon Diggs": "WAS",
    "Jordan Love": "GB",
    "Brock Purdy": "SF",
    "KC Concepcion": "CLE",
    "Jordan Mason": "MIN",
    "Jacory Croskey-Merritt": "WAS",
    "Quentin Johnston": "LAC",
    "Alec Pierce": "IND",
    "Matthew Stafford": "LAR",
    "Keaton Mitchell": "LAC",
    "Jake Ferguson": "DAL",
    "Woody Marks": "HOU",
    "Trevor Lawrence": "JAX",
    "Matthew Golden": "GB",
    "Dalton Kincaid": "BUF",
    "Travis Kelce": "KC",
    "Travis Hunter": "JAX",
    "Jared Goff": "DET",
    "Michael Pittman Jr.": "PIT",
    "Kyler Murray": "MIN",
    "Mark Andrews": "BAL",
    "Bo Nix": "DEN",
    "Khalil Shakir": "BUF",
    "George Kittle": "SF",
    "Tyler Allgeier": "ARI",
    "Omar Cooper Jr.": "NYJ",
    "Baker Mayfield": "TB",
    "Dallas Goedert": "PHI",
    "Deebo Samuel": "FA",
    "Jalen Coker": "CAR",
    "Dylan Sampson": "CLE",
    "De'Zhaun Stribling": "SF",
    "Tyjae Spears": "TEN",
    "Jordyn Tyson": "NO",
    "Oronde Gadsden II": "LAC",
    "Jauan Jennings": "MIN",
    "Rashid Shaheed": "SEA",
    "Sam Darnold": "SEA",
    "Tyler Shough": "NO",
    "Juwan Johnson": "NO",
    "Jonah Coleman": "DEN",
    "Zach Charbonnet": "SEA",
    "Brian Robinson Jr.": "ATL",
    "Keenan Allen": "IND",
    "Isaiah Likely": "NYG",
    "Tre Tucker": "LV",
    "Denzel Boston": "CLE",
    "Germie Bernard": "PIT",
    "MarShawn Lloyd": "GB",
    "Braelon Allen": "NYJ",
    "Jalen McMillan": "TB",
    "Calvin Ridley": "TEN",
    "Isiah Pacheco": "DET",
    "Hunter Henry": "NE",
    "Ja'Kobi Lane": "BAL",
    "Tank Dell": "HOU",
    "C.J. Stroud": "HOU",
    "Tre Harris": "LAC",
    "Jalen Nailor": "LV",
    "Brenton Strange": "JAX",
    "Adonai Mitchell": "NYJ",
    "Pat Bryant": "DEN",
    "Ted Hurst": "TB",
    "Daniel Jones": "IND",
    "Jerry Jeudy": "CLE",
    "Malik Washington": "MIA",
    "Emmett Johnson": "KC",
    "Alvin Kamara": "NO",
    "T.J. Hockenson": "MIN",
    "Cyrus Allen": "KC",
    "Kayshon Boutte": "NE",
    "Sean Tucker": "TB",
    "Malik Willis": "MIA",
    "Zachariah Branch": "ATL",
    "Cooper Kupp": "SEA",
    "Tank Bigsby": "PHI",
    "Dontayvion Wicks": "PHI",
    "Nick Singleton": "TEN",
    "Jaydon Blue": "DAL",
    "Chig Okonkwo": "WAS",
    "Kenyon Sadiq": "NYJ",
    "Bryce Lance": "NO",
    "Kaelon Black": "SF",
    "Tyrone Tracy Jr.": "NYG",
    "Dalton Schultz": "HOU",
    "DeVaughn Vele": "NO",
    "Kaytron Allen": "WAS",
    "George Holani": "SEA",
    "A.J. Barner": "SEA",
    "Isaac TeSlaa": "DET",
    "Mike Washington": "LV",
    "Rashod Bateman": "BAL",
    "Christian Kirk": "SF",
    "Jaylin Noel": "HOU",
    "Darren Waller": "CAR",
    # MLB
    "Aaron Judge": "NYY",
    "Shohei Ohtani": "LAD",
    "Bobby Witt Jr.": "KC",
    "Ronald Acuna Jr.": "ATL",
    "Juan Soto": "NYM",
    "Elly De La Cruz": "CIN",
    "Tarik Skubal": "DET",
    "Jose Ramirez": "CLE",
    "Vladimir Guerrero Jr.": "TOR",
    "Corbin Carroll": "ARI",
    "Paul Skenes": "PIT",
    "Julio Rodriguez": "SEA",
    "Kyle Tucker": "HOU",
    "Fernando Tatis Jr.": "SD",
    "Gunnar Henderson": "BAL",
    "Nick Kurtz": "OAK",
    "Yordan Alvarez": "HOU",
    "Zach Neto": "LAA",
    "Jackson Chourio": "MIL",
    "Garrett Crochet": "BOS",
    "Francisco Lindor": "NYM",
    "James Wood": "WSH",
    "Logan Gilbert": "SEA",
    "Junior Caminero": "TB",
    "Cristopher Sanchez": "PHI",
    "Wyatt Langford": "TEX",
    "Trea Turner": "PHI",
    "Ketel Marte": "ARI",
    "Kyle Schwarber": "PHI",
    "Pete Alonso": "BAL",
    "Cal Raleigh": "SEA",
    "Pete Crow-Armstrong": "CHC",
    "Jazz Chisholm Jr.": "NYY",
    "Jackson Merrill": "SD",
    "Freddie Freeman": "LAD",
    "Yoshinobu Yamamoto": "LAD",
    "Jarren Duran": "BOS",
    "Austin Riley": "ATL",
    "Bryan Woo": "SEA",
    "Michael Harris II": "ATL",
    "Manny Machado": "SD",
    "Max Fried": "NYY",
    "George Kirby": "SEA",
    "Brent Rooker": "OAK",
    "Jacob deGrom": "TEX",
    "Bryce Harper": "PHI",
    "Brice Turang": "MIL",
    "Bo Bichette": "TB",
    "Blake Snell": "LAD",
    "CJ Abrams": "WSH",
    "Hunter Greene": "CIN",
    "Matt Olson": "ATL",
    "Roman Anthony": "BOS",
    "Corey Seager": "TEX",
    "Seiya Suzuki": "CHC",
    "Chris Sale": "ATL",
    "Jeremy Pena": "HOU",
    "Rafael Devers": "SF",
    "Hunter Brown": "HOU",
    "Oneil Cruz": "PIT",
    "Cole Ragans": "KC",
    "Geraldo Perdomo": "ARI",
    "Riley Greene": "DET",
    "Joe Ryan": "MIN",
    "Mason Miller": "SD",
    "Logan Webb": "SF",
    "Mookie Betts": "LAD",
    "Framber Valdez": "HOU",
    "Josh Hader": "HOU",
    "Tyler Soderstrom": "OAK",
    "Teoscar Hernandez": "LAD",
    "Edwin Diaz": "LAD",
    "Josh Naylor": "SEA",
    "Jose Altuve": "HOU",
    "George Springer": "TOR",
    "Dylan Crews": "WSH",
    "Aroldis Chapman": "BOS",
    "Trevor Story": "BOS",
    "Jacob Wilson": "OAK",
    "William Contreras": "MIL",
    "Luis Robert Jr.": "CWS",
    "Cade Smith": "CLE",
    "Spencer Schwellenbach": "ATL",
    "Jhoan Duran": "PHI",
    "Nico Hoerner": "CHC",
    "Dylan Cease": "TOR",
    "Christian Yelich": "MIL",
    "Byron Buxton": "MIN",
    "Andres Munoz": "SEA",
    "Zack Wheeler": "PHI",
    "Maikel Garcia": "KC",
    "Mike Trout": "LAA",
    "Ian Happ": "CHC",
    "Devin Williams": "NYM",
    "Michael Busch": "CHC",
    "Jacob Misiorowski": "MIL",
    "Jordan Westburg": "BAL",
    "Ben Rice": "NYY",
    "Kyle Bradish": "BAL",
    "Willson Contreras": "STL",
    "Drew Rasmussen": "TB",
    "Vinnie Pasquantino": "KC",
    "Alex Bregman": "HOU",
    "Alec Bohm": "PHI",
    "Jonathan Aranda": "TB",
    "Freddy Peralta": "MIL",
    "David Bednar": "NYY",
    "Isaac Paredes": "HOU",
    "Eury Perez": "MIA",
    "Bryan Reynolds": "PIT",
    "Willy Adames": "SF",
    "Jesus Luzardo": "PHI",
    "Jo Adell": "LAA",
    "Brenton Doyle": "COL",
    "Jac Caglianone": "KC",
    "Jung Hoo Lee": "SF",
    "Joe Musgrove": "SD",
    "Jeff Hoffman": "TOR",
    "Nolan McLean": "NYM",
    "Alec Burleson": "STL",
    "Randy Arozarena": "SEA",
    "Gavin Williams": "CLE",
    "Griffin Jax": "TB",
    "Agustin Ramirez": "MIA",
    "Ezequiel Tovar": "COL",
    "Tanner Bibee": "CLE",
    "Xavier Edwards": "MIA",
    "Ryan Helsley": "BAL",
    "Andy Pages": "LAD",
    "Nick Pivetta": "SD",
    "Kevin Gausman": "TOR",
    "Yandy Diaz": "TB",
    "Shea Langeliers": "OAK",
    "Luke Keaschall": "MIN",
    "Brandon Lowe": "TB",
    "Ceddanne Rafaela": "BOS",
    "Matt Chapman": "SF",
    "Sonny Gray": "BOS",
    "Marcell Ozuna": "ATL",
    "Josh Lowe": "TB",
    "Steven Kwan": "CLE",
    "Jackson Holliday": "BAL",
    "Trevor Megill": "MIL",
    "Kyle Stowers": "MIA",
    "Brandon Nimmo": "TEX",
    "Tyler Glasnow": "LAD",
    "Max Muncy": "LAD",
    "Gerrit Cole": "NYY",
    "Salvador Perez": "KC",
    "Ivan Herrera": "STL",
    "Lawrence Butler": "OAK",
    "Kenley Jansen": "DET",
    "Jasson Dominguez": "NYY",
    "Shane McClanahan": "TB",
    "Matt McLain": "CIN",
    "Ranger Suarez": "PHI",
    "Noelvi Marte": "CIN",
    "Brandon Woodruff": "MIL",
    "Sal Stewart": "CIN",
    "Jakob Marsee": "MIA",
    "Shane Baz": "TB",
    "Tommy Edman": "LAD",
    "Christian Walker": "HOU",
    "Shane Bieber": "TOR",
    "Anthony Volpe": "NYY",
    "Gleyber Torres": "DET",
    "Matthew Boyd": "CHC",
    "Spencer Torkelson": "DET",
    "Cade Horton": "CHC",
    "Pete Fairbanks": "TB",
    "Daulton Varsho": "TOR",
    "Andrew Vaughn": "MIL",
    "Chase Burns": "CIN",
    "Dansby Swanson": "CHC",
    "Jorge Polanco": "NYM",
    "Emmet Sheehan": "LAD",
    "Addison Barger": "TOR",
    "Daniel Palencia": "CHC",
    "Wilyer Abreu": "BOS",
    "Nathan Eovaldi": "TEX",
    "Bryce Miller": "SEA",
    "Dylan Beavers": "BAL",
    "Adolis Garcia": "TEX",
    "Trey Yesavage": "TOR",
    "Nick Lodolo": "CIN",
    "Abner Uribe": "MIL",
    "Sandy Alcantara": "MIA",
    "Colson Montgomery": "CWS",
    "Giancarlo Stanton": "NYY",
    "Ryan Pepiot": "TB",
    "Taylor Ward": "BAL",
    "Carlos Estevez": "KC",
    "Will Smith": "LAD",
    "Shota Imanaga": "CHC",
    "Carlos Rodon": "NYY",
    "Heliot Ramos": "SF",
    "Bubba Chandler": "PIT",
    "TJ Friedl": "CIN",
    "Kris Bubic": "KC",
    "Drake Baldwin": "ATL",
    "Brendan Donovan": "STL",
    "Brett Baty": "NYM",
    "Nick Castellanos": "PHI",
    "Konnor Griffin": "PIT",
    "Hunter Goodman": "COL",
    "Royce Lewis": "MIN",
    "Trent Grisham": "NYY",
    "Masyn Winn": "STL",
    "Pablo Lopez": "MIN",
    "Ramon Laureano": "SD",
    "Spencer Strider": "ATL",
    "Adley Rutschman": "BAL",
    "Evan Carter": "TEX",
    "Emilio Pagan": "CIN",
    "Sal Frelick": "MIL",
    "Justin Steele": "CHC",
    "Reese Olson": "DET",
    "Luis Garcia Jr.": "WSH",
    "Kerry Carpenter": "DET",
    "Jameson Taillon": "CHC",
    "Anthony Santander": "TOR",
    "Andres Gimenez": "TOR",
    "Spencer Steer": "CIN",
    "Mark Vientos": "NYM",
    "Daylen Lile": "WSH",
    "Reid Detmers": "LAA",
    "Sean Manaea": "NYM",
    "Bryson Stott": "PHI",
    "Cody Ponce": "TOR",
    "Marcus Semien": "NYM",
    "Colt Keith": "DET",
    "Jordan Lawlar": "ARI",
    "Samuel Basallo": "BAL",
    "Caleb Durbin": "MIL",
    "Jesus Sanchez": "HOU",
    "Ryan Mountcastle": "BAL",
    "Reynaldo Lopez": "ATL",
    "Kevin McGonigle": "DET",
    "Parker Messick": "CLE",
    "Marcelo Meyer": "BOS",
    "Riley O'Brien": "STL",
    "Xander Bogaerts": "SD",
    "Josh Bell": "MIN",
    "Dennis Santana": "PIT",
    "Clay Holmes": "NYM",
    "Josh Jung": "TEX",
    "Jordan Beck": "COL",
    "Jurickson Profar": "ATL",
    "Zebby Matthews": "MIN",
    "Matt Shaw": "CHC",
    "Yainer Diaz": "HOU",
    "Logan Henderson": "MIL",
    "Cam Schlitter": "NYY",
    "Lars Nootbaar": "STL",
    "Noah Cameron": "KC",
    "Ozzie Albies": "ATL",
    "Parker Meadows": "DET",
    "Luis Castillo": "SEA",
    "Ryan Walker": "SF",
    "Carlos Correa": "HOU",
    "Kyle Manzardo": "CLE",
    "Bryce Eldridge": "SF",
    "Braxton Ashcraft": "PIT",
    "Merrill Kelly": "ARI",
    "Gabriel Moreno": "ARI",
    "Tyler O'Neill": "BAL",
    "Kodai Senga": "NYM",
    "Nolan Arenado": "STL",
    "Cristian Javier": "HOU",
    "Ernie Clement": "TOR",
    "MacKenzie Gore": "WSH",
    "Triston Casas": "BOS",
    "Roki Sasaki": "LAD",
    "Nolan Schanuel": "LAA",
    "JJ Wetherholt": "STL",
    "Mike Yastrzemski": "ATL",
    "Cam Smith": "HOU",
    "Chandler Simpson": "TB",
    "Jorge Soler": "LAA",
    "Walker Jenkins": "MIN",
    "Robert Suarez": "ATL",
    "Lenyn Sosa": "CWS",
    "Otto Lopez": "MIA",
    "Jake Burger": "TEX",
    # NHL
    "Connor McDavid": "EDM",
    "Nathan MacKinnon": "COL",
    "Nikita Kucherov": "TBL",
    "Macklin Celebrini": "SJS",
    "Leon Draisaitl": "EDM",
    "David Pastrnak": "BOS",
    "Kirill Kaprizov": "MIN",
    "Cale Makar": "COL",
    "Jason Robertson": "DAL",
    "Matt Boldy": "MIN",
    "Zach Werenski": "CBJ",
    "Quinn Hughes": "MIN",
    "Andrei Vasilevskiy": "TBL",
    "Martin Necas": "COL",
    "Nick Suzuki": "MTL",
    "Wyatt Johnston": "DAL",
    "Auston Matthews": "TOR",
    "Jack Hughes": "NJD",
    "Cole Caufield": "MTL",
    "Brady Tkachuk": "FLA",
    "Evan Bouchard": "EDM",
    "Jack Eichel": "VGK",
    "Mikko Rantanen": "DAL",
    "Matthew Tkachuk": "FLA",
    "Lane Hutson": "MTL",
    "Logan Thompson": "WSH",
    "Connor Hellebuyck": "WPG",
    "Ilya Sorokin": "NYI",
    "Cutter Gauthier": "ANA",
    "Kyle Connor": "WPG",
    "Tage Thompson": "BUF",
    "Mark Scheifele": "WPG",
    "Dylan Guenther": "UTA",
    "Leo Carlsson": "ANA",
    "Jake Guentzel": "TBL",
    "Brandon Hagel": "TBL",
    "Sam Reinhart": "FLA",
    "Aleksander Barkov": "FLA",
    "Rasmus Dahlin": "BUF",
    "Matthew Schaefer": "NYI",
    "Jake Oettinger": "DAL",
    "Igor Shesterkin": "NYR",
    "Clayton Keller": "UTA",
    "William Nylander": "TOR",
    "Sidney Crosby": "PIT",
    "Artemi Panarin": "LAK",
    "Adrian Kempe": "LAK",
    "Alex DeBrincat": "DET",
    "Mitch Marner": "VGK",
    "Tim Stutzle": "OTT",
    "Juraj Slafkovsky": "MTL",
    "Kirill Marchenko": "CBJ",
    "Darren Raddysh": "TOR",
    "Scott Wedgewood": "COL",
    "Jesper Wallstedt": "MIN",
    "Robert Thomas": "STL",
    "Dylan Holloway": "STL",
    "Jimmy Snuggerud": "STL",
    "Adam Fantilli": "CBJ",
    "Will Smith": "SJS",
    "Brayden Point": "TBL",
    "Jeremy Swayman": "BOS",
    "Jake Sanderson": "OTT",
    "Jakob Chychrun": "WSH",
    "Connor Bedard": "CHI",
    "Mika Zibanejad": "NYR",
    "Filip Forsberg": "NSH",
    "Dylan Larkin": "DET",
    "Porter Martone": "PHI",
    "Jesper Bratt": "NJD",
    "Lucas Raymond": "DET",
    "Drake Batherson": "OTT",
    "Ivan Demidov": "MTL",
    "Beckett Sennecke": "ANA",
    "Logan Cooley": "UTA",
    "Moritz Seider": "DET",
    "Adam Fox": "NYR",
    "Pavel Dorofeyev": "NYR",
    "Jacob Markstrom": "FLA",
    "Brandon Bussi": "CAR",
    "Gavin McKenna": "TOR",
    "John Tavares": "TOR",
    "Nick Schmaltz": "UTA",
    "Bo Horvat": "NYI",
    "Tom Wilson": "WSH",
    "Roope Hintz": "DAL",
    "Zach Hyman": "EDM",
    "Timo Meier": "NJD",
    "Miro Heiskanen": "DAL",
    "Jackson LaCombe": "ANA",
    "Jakub Dobes": "MTL",
    "Mackenzie Blackwood": "COL",
    "Brock Faber": "MIN",
    "Erik Karlsson": "PIT",
    "Roman Josi": "NSH",
    "Sebastian Aho": "CAR",
    "Nico Hischier": "NJD",
    "J.T. Miller": "NYR",
    "Mark Stone": "VGK",
    "Steven Stamkos": "NSH",
    "Sam Bennett": "FLA",
    "Alex Ovechkin": "WSH",
    "Matthew Knies": "TOR",
    "Rickard Rakell": "PIT",
    "Bryan Rust": "PIT",
    "Andrei Svechnikov": "CAR",
    "Nikolaj Ehlers": "CAR",
    "Joel Eriksson Ek": "MIN",
    "Quinton Byfield": "LAK",
    "Anton Frondell": "CHI",
    "Morgan Geekie": "BOS",
    "Nazem Kadri": "COL",
    "Brock Nelson": "COL",
    "Cole Hutson": "WSH",
    "Victor Hedman": "TBL",
    "John Carlson": "TBL",
    "Karel Vejmelka": "UTA",
    "Sergei Bobrovsky": "TOR",
    "Mathew Barzal": "NYI",
    "Logan Stankoven": "CAR",
    "Jackson Blake": "CAR",
    "Travis Konecny": "PHI",
    "Jordan Kyrou": "WSH",
    "Alex Tuch": "WSH",
    "Trevor Zegras": "PHI",
    "Dylan Strome": "WSH",
    "Gabriel Vilardi": "WPG",
    "Alexis Lafreniere": "NYR",
    "Evgeni Malkin": "PIT",
    "Brad Marchand": "FLA",
    "Ukko-Pekka Luukkonen": "BUF",
    "Mikhail Sergachev": "UTA",
    "Charlie McAvoy": "BOS",
    "Vincent Trocheck": "UTA",
    "Josh Doan": "BUF",
    "Zach Benson": "BUF",
    "Elias Pettersson": "VAN",
    "Pavel Zacha": "BOS",
    "Ryan O'Reilly": "NSH",
    "Dylan Cozens": "OTT",
    "Mason Marchment": "SJS",
    "Matt Duchene": "DAL",
    "Carter Verhaeghe": "FLA",
    "William Eklund": "OTT",
    "Shayne Gostisbehere": "CAR",
    "Dougie Hamilton": "NJD",
    "Josh Morrissey": "WPG",
    "Noah Dobson": "MTL",
    "Brandt Clarke": "LAK",
    "Shea Theodore": "VGK",
    "Linus Ullmark": "OTT",
    "Carter Hart": "VGK",
    "Gabriel Landeskog": "COL",
    "Ryan Nugent-Hopkins": "EDM",
    "Mats Zuccarello": "LAK",
    "JJ Peterka": "BOS",
    "Egor Chinakhov": "PIT",
    "Gabe Perreault": "NYR",
    "Aliaksei Protas": "WSH",
    "Valeri Nichushkin": "CBJ",
    "Ivar Stenberg": "SJS",
    "MacKenzie Weegar": "UTA",
    "Brandon Montour": "SEA",
    "Bowen Byram": "CHI",
    "Joel Hofer": "STL",
    "Dan Vladar": "PHI",
    "Seth Jones": "FLA",
    "Thomas Harley": "DAL",
    "Vince Dunn": "SEA",
    "Philip Broberg": "STL",
    "Lukas Dostal": "ANA",
    "Spencer Knight": "CHI",
    "Patrick Kane": "CHI",
    "Frank Nazar": "CHI",
    "Anthony Cirelli": "TBL",
    "Ryan Leonard": "WSH",
    "Michael Misa": "SJS",
    "Mikael Granlund": "ANA",
    "Jack Roslovic": "TOR",
    "Mason McTavish": "STL",
    "Jake DeBrusk": "VAN",
    "Konsta Helenius": "BUF",
    "James Hagens": "BOS",
    "Brock Boeser": "VAN",
    "Artturi Lehkonen": "COL",
    "Ilya Protas": "WSH",
    "Jet Greaves": "CBJ",
    "Jacob Fowler": "MTL",
    "Juuse Saros": "NSH",
    "Simon Nemec": "CGY",
    "Rasmus Andersson": "VGK",
    "Mattias Samuelsson": "BUF",
    "Luke Hughes": "NJD",
    "Anthony Mantha": "NJD",
    "Tomas Hertl": "VGK",
    "Victor Eklund": "NYI",
    "Igor Chernyshov": "SJS",
    "Matvei Michkov": "PHI",
    "Blake Coleman": "MIN",
    "Luke Evangelista": "NSH",
    "Collin Graf": "SJS",
    "Mavrik Bourque": "NSH",
    "Ryan Hartman": "MIN",
    "Alex Lyon": "BUF",
    "John Gibson": "DET",
    "Filip Hronek": "VAN",
    "Thomas Chabot": "OTT",
    "Taylor Hall": "CAR",
    "Tyson Foerster": "PHI",
    "Matt Savoie": "EDM",
    "Bobby McMann": "SEA",
    "Marco Rossi": "VAN",
    "Anton Lundell": "FLA",
    "Charlie Coyle": "CBJ",
    "Anders Lee": "UTA",
    "Jacob Trouba": "SJS",
    "Darnell Nurse": "SJS",
    "Viktor Arvidsson": "DET",
    "Josh Norris": "BUF",
    "Kiefer Sherwood": "SJS",
    "Tyler Bertuzzi": "CHI",
    "Zayne Parekh": "CGY",
    "Sam Rinzel": "CHI",
    "Alexander Nikishin": "CAR",
    "Justin Faulk": "DET",
    "Yaroslav Askarov": "SJS",
    "Frederik Andersen": "EDM",
    "Darcy Kuemper": "LAK",
    "Jack Quinn": "BUF",
    "Brett Howden": "VGK",
    "Chris Kreider": "ANA",
    "Connor McMichael": "STL",
    "Elias Lindholm": "BOS",
    "Matt Coronato": "CGY",
    "Matvei Gridin": "CGY",
    "Artyom Levshunov": "CHI",
    "Zeev Buium": "VAN",
    "Jake Allen": "NJD",
    "Arturs Silovs": "PIT",
    "Logan Mailloux": "STL",
    "Sam Malinski": "COL",
    "K'Andre Miller": "CAR",
    "Noah Hanifin": "VGK",
    "Colton Parayko": "STL",
    "William Karlsson": "VGK",
    "Easton Cowen": "TOR",
    "Shane Pinto": "OTT",
    "Carter Yakemchuk": "OTT",
    "Neal Pionk": "WPG",
    "Dustin Wolf": "CGY",
    # NBA
    "Nikola Jokic": "DEN",
    "Victor Wembanyama": "SAS",
    "Shai Gilgeous-Alexander": "OKC",
    "Luka Doncic": "LAL",
    "Tyrese Maxey": "PHI",
    "Cade Cunningham": "DET",
    "Giannis Antetokounmpo": "MIA",
    "Jalen Johnson": "ATL",
    "Donovan Mitchell": "CLE",
    "Anthony Edwards": "MIN",
    "Cooper Flagg": "DAL",
    "Jayson Tatum": "BOS",
    "Amen Thompson": "HOU",
    "Scottie Barnes": "TOR",
    "Jamal Murray": "DEN",
    "Alperen Sengun": "HOU",
    "Karl-Anthony Towns": "NYK",
    "Kevin Durant": "HOU",
    "Mikal Bridges": "NYK",
    "Tyrese Haliburton": "IND",
    "James Harden": "CLE",
    "Jaylen Brown": "BOS",
    "Chet Holmgren": "OKC",
    "Kawhi Leonard": "TOR",
    "Jalen Duren": "DET",
    "Evan Mobley": "CLE",
    "Deni Avdija": "POR",
    "Devin Booker": "PHX",
    "Pascal Siakam": "IND",
    "Paolo Banchero": "ORL",
    "Trey Murphy III": "NOP",
    "Stephon Castle": "SAS",
    "Kon Knueppel": "CHA",
    "Kyrie Irving": "DAL",
    "Josh Giddey": "CHI",
    "VJ Edgecombe": "PHI",
    "Jalen Brunson": "NYK",
    "Austin Reaves": "LAL",
    "Jalen Williams": "OKC",
    "Darius Garland": "LAC",
    "Domantas Sabonis": "SAC",
    "Keyonte George": "UTAH",
    "Anthony Davis": "WAS",
    "Lauri Markkanen": "UTAH",
    "LeBron James": "LAL",
    "Paul George": "PHI",
    "Dejounte Murray": "NOP",
    "Michael Porter Jr.": "BKN",
    "Matas Buzelis": "CHI",
    "Ja Morant": "MEM",
    "Brandon Miller": "CHA",
    "Trae Young": "WAS",
    "Nickeil Alexander-Walker": "ATL",
    "Alex Sarr": "WAS",
    "Stephen Curry": "GSW",
    "Zion Williamson": "NOP",
    "Jaren Jackson Jr.": "UTAH",
    "LaMelo Ball": "CHA",
    "Bam Adebayo": "MIA",
    "Tyler Herro": "MIA",
    "De'Aaron Fox": "SAS",
    "Fred VanVleet": "HOU",
    "Anthony Black": "ORL",
    "Brandon Ingram": "LAC",
    "Saddiq Bey": "NOP",
    "Damian Lillard": "POR",
    "CJ McCollum": "ATL",
    "Franz Wagner": "ORL",
    "Desmond Bane": "ORL",
    "Nikola Vucevic": "BOS",
    "Joel Embiid": "PHI",
    "RJ Barrett": "TOR",
    "Scoot Henderson": "POR",
    "Zach Edey": "MEM",
    "Donovan Clingan": "POR",
    "Jarrett Allen": "CLE",
    "Norman Powell": "MIA",
    "Payton Pritchard": "BOS",
    "Shaedon Sharpe": "POR",
    "Derik Queen": "NOP",
    "Jalen Green": "PHX",
    "Reed Sheppard": "HOU",
    "Andrew Wiggins": "MIA",
    "DeMar DeRozan": "SAC",
    "Rudy Gobert": "MIN",
    "Jrue Holiday": "POR",
    "Derrick White": "BOS",
    "Miles Bridges": "CHA",
    "OG Anunoby": "NYK",
    "Ivica Zubac": "IND",
    "Julius Randle": "MIN",
    "Andrew Nembhard": "IND",
    "Dylan Harper": "SAS",
    "Jeremiah Fears": "NOP",
    "Josh Hart": "NYK",
    "Anfernee Simons": "CHI",
    "Jaden McDaniels": "MIN",
    "Walker Kessler": "UTAH",
    "Grayson Allen": "PHX",
    "Jalen Suggs": "ORL",
    "Aaron Gordon": "DEN",
    "Kyshawn George": "WAS",
    "Jabari Smith Jr.": "HOU",
    "Ausar Thompson": "DET",
    "Toumani Camara": "POR",
    "Ace Bailey": "UTAH",
    "Immanuel Quickley": "TOR",
    "Onyeka Okongwu": "ATL",
    "Egor Demin": "BKN",
    "Dyson Daniels": "ATL",
    "Deandre Ayton": "LAL",
    "Myles Turner": "MIL",
    "Tre Jones": "CHI",
    "Neemias Queta": "BOS",
    "Mark Williams": "PHX",
    "Ryan Rollins": "MIL",
    "Jakob Poeltl": "TOR",
    "Kevin Porter Jr.": "MIL",
    "P.J. Washington": "DAL",
    "Jaime Jaquez Jr.": "MIA",
    "Dillon Brooks": "PHX",
    "Kel'el Ware": "MIA",
    "Isaiah Collier": "UTAH",
    "Devin Vassell": "SAS",
    "Jerami Grant": "POR",
    "Ayo Dosunmu": "MIN",
    "John Collins": "LAC",
    "Kristaps Porzingis": "GSW",
    "Nic Claxton": "BKN",
    "Davion Mitchell": "MIA",
    "Brice Sensabaugh": "UTAH",
    "Bennedict Mathurin": "LAC",
    "Santi Aldama": "MEM",
    "Peyton Watson": "DEN",
    "Isaiah Hartenstein": "OKC",
    "Donte DiVincenzo": "MIN",
    "Naz Reid": "MIN",
    "Coby White": "CHA",
    "Bilal Coulibaly": "WAS",
    "Moussa Diabate": "CHA",
    "Dennis Schroder": "CLE",
    "Cason Wallace": "OKC",
    "Ty Jerome": "MEM",
    "Jusuf Nurkic": "UTAH",
    "Kyle Kuzma": "MIL",
    "Collin Sexton": "CHI",
    "Daniel Gafford": "DAL",
    "Kyle Filipowski": "UTAH",
    "Naji Marshall": "DAL",
    "Christian Braun": "DEN",
    # CFB
    "Jeremiah Smith": "Ohio State",
    "Dante Moore": "Oregon",
    "Trinidad Chambliss": "Ole Miss",
    "Malachi Toney": "Miami",
    "Leonard Moore": "Notre Dame",
    "Colin Simmons": "Texas",
    "Jordan Seaton": "LSU",
    "Kewan Lacy": "Ole Miss",
    "Arch Manning": "Texas",
    "Jayden Maiava": "USC",
    "Cam Coleman": "Texas",
    "Darian Mensah": "Miami",
    "Trevor Goosby": "Texas",
    "David Stone": "Oklahoma",
    "Dylan Stewart": "South Carolina",
    "Xavier Atkins": "Auburn",
    "CJ Carr": "Notre Dame",
    "C.J. Carr": "Notre Dame",
    "Julian Sayin": "Ohio State",
    "Mark Fletcher": "Miami",
    "Sammy Brown": "Clemson",
    "A'Mauri Washington": "Oregon",
    "Carter Smith": "Indiana",
    "Ahmad Moten Sr.": "Miami",
    "Ahmad Hardy": "Missouri",
    "Kevin Jennings": "SMU",
    "Will Echoles": "Ole Miss",
    "Anthony Smith": "Minnesota",
    "Duce Robinson": "Florida State",
    "KJ Bolden": "Georgia",
    "A.J. Holmes Jr.": "Texas Tech",
    "Bray Hubbard": "Alabama",
    "Kyngstonn Viliamu-Asa": "Notre Dame",
    "Clev Lubin": "Louisville",
    "Cayden Green": "Missouri",
    "Rasheem Biles": "Texas Tech",
    "John Henry Daley": "Michigan",
    "Kade Pieper": "Iowa",
    "Evan Tengesdahl": "Cincinnati",
    "KJ Duff": "Rutgers",
    "Austin Romaine": "Texas Tech",
    "Teitum Tuioti": "Oregon",
    "Matayo Uiagalelei": "Oregon",
    "Trevor Lauck": "Iowa",
    "Mario Craver": "Texas A&M",
    "Caleb Hawkins": "Oklahoma State",
    "Jadan Baugh": "Florida",
    "Dijon Lee Jr.": "Alabama",
    "Brandon Finney Jr.": "Oregon",
    "Sam Leavitt": "LSU",
    "Bryce Fitzgerald": "Miami",
    "Brauntae Johnson": "Notre Dame",
    "Jontez Williams": "USC",
    "Amare Ferrell": "Indiana",
    "Kelley Jones": "Mississippi State",
    "LJ Martin": "BYU",
    "Jamari Johnson": "Oregon",
    # CBB
    "Thomas Haugh": "Florida",
    "Alex Condon": "Florida",
    "Cayden Boozer": "Duke",
    "Caleb Holt": "Arizona",
    "Tyler Tanner": "Vanderbilt",
    "Jeremy Fears Jr.": "Michigan State",
    "Tyran Stokes": "Kansas",
    "Juke Harris": "Tennessee",
    "Urban Klavzar": "Florida",
    "Isaiah Brown": "Florida",
    "Flory Bidunga": "Kansas",
}


_SUFFIX_RE = re.compile(r"\s+(Jr\.?|Sr\.?|II|III|IV)$")
_ACCENTS = str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN")


def _normalize_name(name: str) -> str:
    return _SUFFIX_RE.sub("", name.translate(_ACCENTS)).strip().lower()


_PLAYER_TEAM_NORM: dict[str, str] = {_normalize_name(k): v for k, v in PLAYER_TEAM.items()}


@dataclass
class Player:
    name: str
    sport: str
    pos: str
    age: int | None
    class_year: int | None
    skill: int
    health: int
    score: float = field(init=False)
    draft_value: float = field(default=0.0)
    status: str | None = field(default=None)
    pos_rank: int = field(default=0)
    last_value: float = field(default=0.0)
    team: str = field(default="")

    def __post_init__(self) -> None:
        # This is a redraft for one season, not a dynasty league — age and
        # class year are display info only. A veteran having a great year
        # ranks the same as a rookie having the same great year; only
        # current talent and durability-for-this-season matter.
        self.score = round(self.skill * 0.95 + self.health * 0.05, 2)
        self.status = PLAYER_STATUS.get(self.name)
        self.team = PLAYER_TEAM.get(self.name) or _PLAYER_TEAM_NORM.get(_normalize_name(self.name), "")

    @property
    def age_display(self) -> str:
        if self.age is not None:
            return str(self.age)
        return {1: "Fr", 2: "So", 3: "Jr", 4: "Sr"}.get(self.class_year or 1, "?")


SPORTS: list[str] = ["NFL", "MLB", "NHL", "NBA", "CBB", "CFB"]


# ---------------------------------------------------------------------------
# NFL — pro (name, pos, age, skill, health)
# ---------------------------------------------------------------------------

NFL_RAW: list[tuple[str, str, int, int, int]] = [
    ("Justin Fields", "QB", 25, 15, 80),
    ("Patrick Mahomes", "QB", 30, 65.1, 85),
    ("Garrett Nussmeier", "QB", 25, 15, 80),
    ("Chris Oladokun", "QB", 25, 15, 80),
    ("Emari Demercado", "RB", 25, 15, 80),
    ("Emmett Johnson", "RB", 25, 31.2, 80),
    ("Jaydn Ott", "RB", 25, 15, 80),
    ("Brashard Smith", "RB", 25, 15, 80),
    ("EJ Smith", "RB", 25, 15, 80),
    ("Kenneth Walker III", "RB", 25, 91.8, 78),
    ("Cyrus Allen", "WR", 25, 30.0, 80),
    ("Andrew Armstrong", "WR", 25, 15, 80),
    ("Jason Brownlee", "WR", 25, 15, 80),
    ("Jeff Caldwell", "WR", 25, 15, 80),
    ("Jacob De Jesus", "WR", 25, 15, 80),
    ("Omari Evans", "WR", 25, 15, 80),
    ("Jimmy Holiday", "WR", 25, 15, 80),
    ("Xavier Loyd", "WR", 25, 15, 80),
    ("Nikko Remigio", "WR", 25, 15, 80),
    ("Rashee Rice", "WR", 25, 90.2, 78),
    ("Jalen Royals", "WR", 25, 15, 80),
    ("Tyquan Thornton", "WR", 25, 15, 80),
    ("Jeff Weimer", "WR", 25, 15, 80),
    ("Xavier Worthy", "WR", 22, 57.9, 80),
    ("Jake Briningstool", "TE", 25, 15, 80),
    ("Noah Gray", "TE", 25, 15, 80),
    ("Travis Kelce", "TE", 36, 51.5, 75),
    ("Mason Pline", "TE", 25, 15, 80),
    ("Tre Watson", "TE", 25, 15, 80),
    ("Jared Wiley", "TE", 25, 15, 80),
    ("Harrison Butker", "K", 25, 15, 80),
    ("Matt Araiza", "P", 25, 15, 80),
    ("James Winchester", "LS", 25, 15, 80),
    ("Josh Allen", "QB", 29, 87.0, 88),
    ("Kyle Allen", "QB", 25, 15, 80),
    ("Shane Buechele", "QB", 25, 15, 80),
    ("James Cook III", "RB", 25, 15, 80),
    ("Ray Davis", "RB", 25, 15, 80),
    ("Frank Gore Jr.", "RB", 25, 15, 80),
    ("Ty Johnson", "RB", 25, 15, 80),
    ("Ian Wheeler", "RB", 25, 15, 80),
    ("Skyler Bell", "WR", 25, 15, 80),
    ("Keon Coleman", "WR", 23, 15, 82),
    ("Mac Dalena", "WR", 25, 15, 80),
    ("Stephen Gosnell", "WR", 25, 15, 80),
    ("Mecole Hardman Jr.", "WR", 25, 15, 80),
    ("Ja'Mori Maclin", "WR", 25, 15, 80),
    ("DJ Moore", "WR", 25, 15, 80),
    ("Joshua Palmer", "WR", 25, 15, 80),
    ("Dante Pettis", "WR", 25, 15, 80),
    ("Khalil Shakir", "WR", 25, 48.7, 85),
    ("Tyrell Shavers", "WR", 25, 15, 80),
    ("Trent Sherfield", "WR", 25, 15, 80),
    ("Quentin Skinner", "WR", 25, 15, 80),
    ("Max Tomczak", "WR", 25, 15, 80),
    ("Jackson Hawes", "TE", 25, 15, 80),
    ("Dalton Kincaid", "TE", 25, 51.9, 78),
    ("Dawson Knox", "TE", 25, 15, 80),
    ("Keleki Latu", "TE", 25, 15, 80),
    ("Shane Zylstra", "TE", 25, 15, 80),
    ("Tyler Bass", "K", 25, 15, 80),
    ("Mitch Wishnowsky", "P", 25, 15, 80),
    ("Reid Ferguson", "LS", 25, 15, 80),
    ("Andy Dalton", "QB", 25, 15, 80),
    ("Jalen Hurts", "QB", 27, 67.9, 85),
    ("Tanner McKee", "QB", 25, 15, 80),
    ("Saquon Barkley", "RB", 28, 94.6, 82),
    ("Tank Bigsby", "RB", 25, 27.6, 80),
    ("Will Shipley", "RB", 25, 15, 80),
    ("Hollywood Brown", "WR", 25, 15, 80),
    ("DeVonta Smith", "WR", 25, 83.4, 80),
    ("Elijah Moore", "WR", 25, 15, 80),
    ("Johnny Wilson", "WR", 25, 15, 80),
    ("Grant Calcaterra", "TE", 25, 15, 80),
    ("Dallas Goedert", "TE", 25, 46.7, 80),
    ("Eli Stowers", "TE", 25, 15, 80),
    ("Jake Elliott", "K", 25, 15, 80),
    ("Braden Mann", "P", 25, 15, 80),
    ("Joshua Dobbs", "QB", 25, 15, 80),
    ("Jared Goff", "QB", 31, 50.7, 88),
    ("Jahmyr Gibbs", "RB", 23, 99.0, 85),
    ("Isiah Pacheco", "RB", 25, 36.8, 80),
    ("Amon-Ra St. Brown", "WR", 26, 96.6, 90),
    ("Jameson Williams", "WR", 24, 77.1, 75),
    ("Tyler Conklin", "TE", 25, 15, 80),
    ("Sam LaPorta", "TE", 24, 64.3, 85),
    ("Jake Bates", "K", 25, 15, 80),
    ("Lamar Jackson", "QB", 28, 81.0, 85),
    ("Derrick Henry", "RB", 31, 92.2, 78),
    ("Justice Hill", "RB", 25, 15, 80),
    ("Zay Flowers", "WR", 25, 84.2, 82),
    ("Rashod Bateman", "WR", 25, 21.2, 80),
    ("Mark Andrews", "TE", 25, 49.5, 80),
    ("Tyler Loop", "K", 25, 15, 80),
    ("Jordan Love", "QB", 27, 57.1, 82),
    ("Josh Jacobs", "RB", 27, 87.4, 80),
    ("Christian Watson", "WR", 25, 75.1, 80),
    ("Jayden Reed", "WR", 25, 63.1, 80),
    ("Matthew Golden", "WR", 25, 52.3, 80),
    ("Tucker Kraft", "TE", 24, 67.5, 85),
    ("Trey Smack", "K", 25, 15, 80),
    ("Brock Purdy", "QB", 25, 56.7, 80),
    ("Christian McCaffrey", "RB", 29, 97.0, 62),
    ("Brandon Aiyuk", "WR", 25, 15, 80),
    ("Deebo Samuel Sr.", "WR", 25, 15, 80),
    ("George Kittle", "TE", 32, 48.3, 80),
    ("Eddy Pineiro", "K", 25, 15, 80),
    ("Dak Prescott", "QB", 32, 66.7, 75),
    ("Javonte Williams", "RB", 25, 86.2, 75),
    ("CeeDee Lamb", "WR", 26, 95.4, 88),
    ("George Pickens", "WR", 25, 89.8, 80),
    ("Jake Ferguson", "TE", 25, 53.5, 80),
    ("Brandon Aubrey", "K", 25, 15, 80),
    ("Quinn Ewers", "QB", 25, 15, 80),
    ("De'Von Achane", "RB", 24, 94.2, 78),
    ("Jaylen Wright", "RB", 25, 15, 80),
    ("Tyreek Hill", "WR", 31, 15, 82),
    ("Jaylen Waddle", "WR", 27, 82.2, 82),
    ("Malik Washington", "WR", 25, 31.6, 80),
    ("Jonnu Smith", "TE", 25, 15, 80),
    ("Riley Patterson", "K", 25, 15, 80),
    ("Geno Smith", "QB", 35, 15, 82),
    ("Breece Hall", "RB", 24, 84.6, 75),
    ("Garrett Wilson", "WR", 25, 80.6, 85),
    ("Adonai Mitchell", "WR", 25, 33.6, 80),
    ("Mason Taylor", "TE", 25, 15, 80),
    ("Jason Sanders", "K", 25, 15, 80),
    ("Aaron Rodgers", "QB", 25, 15, 80),
    ("Kaleb Johnson", "RB", 25, 15, 80),
    ("Jaylen Warren", "RB", 25, 73.5, 80),
    ("DK Metcalf", "WR", 28, 69.9, 82),
    ("Roman Wilson", "WR", 25, 15, 80),
    ("Pat Freiermuth", "TE", 25, 15, 80),
    ("Chris Boswell", "K", 25, 15, 80),
    ("Joe Burrow", "QB", 29, 73.9, 78),
    ("Chase Brown", "RB", 25, 91.4, 82),
    ("Ja'Marr Chase", "WR", 25, 98.2, 90),
    ("Tee Higgins", "WR", 27, 85.0, 78),
    ("Mike Gesicki", "TE", 25, 15, 80),
    ("Evan McPherson", "K", 25, 15, 80),
    ("C.J. Stroud", "QB", 24, 35.2, 88),
    ("Nico Collins", "WR", 26, 93.0, 82),
    ("Jayden Higgins", "WR", 25, 15, 80),
    ("Tank Dell", "WR", 25, 35.6, 80),
    ("Dalton Schultz", "TE", 25, 24.0, 80),
    ("Ka'imi Fairbairn", "K", 25, 15, 80),
    ("Bo Nix", "QB", 25, 49.1, 85),
    ("J.K. Dobbins", "RB", 25, 68.7, 80),
    ("RJ Harvey", "RB", 25, 68.3, 80),
    ("Courtland Sutton", "WR", 30, 62.7, 82),
    ("Marvin Mims Jr.", "WR", 25, 15, 80),
    ("Evan Engram", "TE", 31, 15, 75),
    ("Wil Lutz", "K", 25, 15, 80),
    ("Justin Herbert", "QB", 25, 65.9, 80),
    ("Omarion Hampton", "RB", 25, 89.4, 80),
    ("Ladd McConkey", "WR", 23, 83.8, 82),
    ("Quentin Johnston", "WR", 25, 55.1, 80),
    ("David Njoku", "TE", 25, 15, 80),
    ("Cameron Dicker", "K", 25, 15, 80),
    ("Sam Darnold", "QB", 29, 42.7, 80),
    ("Zach Charbonnet", "RB", 25, 41.1, 80),
    ("Jaxon Smith-Njigba", "WR", 25, 97.4, 80),
    ("Cooper Kupp", "WR", 25, 28.0, 80),
    ("Rashid Shaheed", "WR", 25, 43.1, 80),
    ("AJ Barner", "TE", 25, 15, 80),
    ("Jason Myers", "K", 25, 15, 80),
    ("Justin Jefferson", "WR", 26, 95.8, 88),
    ("Bijan Robinson", "RB", 23, 98.6, 88),
    ("Puka Nacua", "WR", 24, 97.8, 78),
    ("A.J. Brown", "WR", 28, 91.0, 82),
    ("Drake London", "WR", 24, 93.8, 85),
    ("Malik Nabers", "WR", 22, 90.6, 82),
    ("Marvin Harrison Jr.", "WR", 23, 71.5, 85),
    ("Brock Bowers", "TE", 23, 92.6, 85),
    ("Trey McBride", "TE", 26, 89.0, 85),
    ("Jonathan Taylor", "RB", 26, 96.2, 78),
    ("Trevor Lawrence", "QB", 26, 52.7, 82),
    ("Matthew Stafford", "QB", 37, 54.3, 75),
    ("Baker Mayfield", "QB", 30, 47.1, 85),
    ("Jayden Daniels", "QB", 25, 75.9, 78),
    ("Kyler Murray", "QB", 28, 49.9, 75),
    ("Rome Odunze", "WR", 23, 74.7, 85),
    ("Terry McLaurin", "WR", 30, 77.5, 85),
    ("Chris Olave", "WR", 25, 88.6, 75),
    ("James Cook", "RB", 25, 95.0, 82),
    ("Alvin Kamara", "RB", 30, 30.8, 78),
    ("Rhamondre Stevenson", "RB", 27, 69.5, 78),
    ("Caleb Williams", "QB", 24, 63.9, 82),
    ("Drake Maye", "QB", 24, 73.1, 85),
    ("J.J. McCarthy", "QB", 23, 15, 78),
    ("Isaiah Pacheco", "RB", 26, 15, 75),
    ("Jerry Jeudy", "WR", 26, 32.0, 82),
    ("Jauan Jennings", "WR", 28, 43.5, 80),
    ("Josh Downs", "WR", 24, 63.5, 82),
    ("Wan'Dale Robinson", "WR", 24, 59.5, 80),
    ("Ricky Pearsall", "WR", 24, 15, 78),
    ("Brian Thomas Jr.", "WR", 23, 72.3, 82),
    ("Tony Pollard", "RB", 28, 71.1, 80),
    ("Aaron Jones", "RB", 30, 60.7, 72),
    ("Najee Harris", "RB", 27, 15, 82),
    ("David Montgomery", "RB", 28, 81.8, 75),
    ("Zack Moss", "RB", 27, 15, 75),
    ("Rachaad White", "RB", 26, 61.1, 80),
    ("Zamir White", "RB", 25, 15, 82),
    ("Tyjae Spears", "RB", 24, 44.7, 78),
    ("Cade Otton", "TE", 26, 15, 82),
    ("Colston Loveland", "TE", 21, 85.4, 82),
    ("Isaiah Likely", "TE", 25, 39.9, 80),
    ("Fernando Mendoza", "QB", 22, 15, 85),
    ("Jeremiyah Love", "RB", 21, 86.6, 85),
    ("Ashton Jeanty", "RB", 24, 93.4, 82),
    ("Travis Etienne Jr.", "RB", 24, 88.2, 82),
    ("Kyren Williams", "RB", 24, 87.8, 82),
    ("Tetairoa Mcmillan", "WR", 24, 85.8, 82),
    ("Bucky Irving", "RB", 24, 83.0, 82),
    ("Cam Skattebo", "RB", 24, 82.6, 82),
    ("D'Andre Swift", "RB", 24, 81.4, 82),
    ("Quinshon Judkins", "RB", 24, 80.2, 82),
    ("Emeka Egbuka", "WR", 24, 79.8, 82),
    ("Mike Evans", "WR", 24, 79.4, 82),
    ("Bhayshul Tuten", "RB", 24, 79.1, 82),
    ("TreVeyon Henderson", "RB", 24, 78.7, 82),
    ("Davante Adams", "WR", 24, 78.3, 82),
    ("Jadarian Price", "RB", 24, 77.9, 82),
    ("Tyler Warren", "TE", 24, 76.7, 82),
    ("Luther Burden III", "WR", 24, 76.3, 82),
    ("Carnell Tate", "WR", 24, 75.5, 82),
    ("D.J. Moore", "WR", 24, 74.3, 82),
    ("Blake Corum", "RB", 24, 72.7, 82),
    ("Parker Washington", "WR", 24, 71.9, 82),
    ("Harold Fannin", "TE", 24, 70.7, 82),
    ("Rico Dowdle", "RB", 24, 70.3, 82),
    ("Jordan Addison", "WR", 24, 69.1, 82),
    ("Makai Lemon", "WR", 24, 67.1, 82),
    ("Michael Wilson", "WR", 24, 66.3, 82),
    ("Jonathon Brooks", "RB", 24, 65.5, 82),
    ("Kyle Monangai", "RB", 24, 64.7, 82),
    ("Chris Godwin", "WR", 24, 62.3, 82),
    ("Chuba Hubbard", "RB", 24, 61.9, 82),
    ("Kyle Pitts", "TE", 24, 61.5, 82),
    ("Jaxson Dart", "QB", 24, 60.3, 82),
    ("Jakobi Meyers", "WR", 24, 59.9, 82),
    ("Chris Rodriguez", "RB", 24, 59.1, 82),
    ("Kenneth Gainwell", "RB", 24, 58.7, 82),
    ("Romeo Doubs", "WR", 24, 58.3, 82),
    ("Stefon Diggs", "WR", 24, 57.5, 82),
    ("KC Concepcion", "WR", 24, 56.3, 82),
    ("Jordan Mason", "RB", 24, 55.9, 82),
    ("Jacory Croskey-Merritt", "RB", 24, 55.5, 82),
    ("Alec Pierce", "WR", 24, 54.7, 82),
    ("Keaton Mitchell", "RB", 24, 53.9, 82),
    ("Woody Marks", "RB", 24, 53.1, 82),
    ("Travis Hunter", "WR", 24, 51.1, 82),
    ("Michael Pittman Jr.", "WR", 24, 50.3, 82),
    ("Tyler Allgeier", "RB", 24, 47.9, 82),
    ("Omar Cooper Jr.", "WR", 24, 47.5, 82),
    ("Deebo Samuel", "WR", 24, 46.3, 82),
    ("Jalen Coker", "WR", 24, 45.9, 82),
    ("Dylan Sampson", "RB", 24, 45.5, 82),
    ("De'Zhaun Stribling", "WR", 24, 45.1, 82),
    ("Jordyn Tyson", "WR", 24, 44.3, 82),
    ("Oronde Gadsden II", "TE", 24, 43.9, 82),
    ("Tyler Shough", "QB", 24, 42.3, 82),
    ("Juwan Johnson", "TE", 24, 41.9, 82),
    ("Jonah Coleman", "RB", 24, 41.5, 82),
    ("Brian Robinson Jr.", "RB", 24, 40.7, 82),
    ("Keenan Allen", "WR", 24, 40.3, 82),
    ("Tre Tucker", "WR", 24, 39.6, 82),
    ("Denzel Boston", "WR", 24, 39.2, 82),
    ("Germie Bernard", "WR", 24, 38.8, 82),
    ("MarShawn Lloyd", "RB", 24, 38.4, 82),
    ("Braelon Allen", "RB", 24, 38.0, 82),
    ("Jalen McMillan", "WR", 24, 37.6, 82),
    ("Calvin Ridley", "WR", 24, 37.2, 82),
    ("Hunter Henry", "TE", 24, 36.4, 82),
    ("Ja'Kobi Lane", "WR", 24, 36.0, 82),
    ("Tre Harris", "WR", 24, 34.8, 82),
    ("Jalen Nailor", "WR", 24, 34.4, 82),
    ("Brenton Strange", "TE", 24, 34.0, 82),
    ("Pat Bryant", "WR", 24, 33.2, 82),
    ("Ted Hurst", "WR", 24, 32.8, 82),
    ("Daniel Jones", "QB", 24, 32.4, 82),
    ("T.J. Hockenson", "TE", 24, 30.4, 82),
    ("Kayshon Boutte", "WR", 24, 29.6, 82),
    ("Sean Tucker", "RB", 24, 29.2, 82),
    ("Malik Willis", "QB", 24, 28.8, 82),
    ("Zachariah Branch", "WR", 24, 28.4, 82),
    ("Dontayvion Wicks", "WR", 24, 27.2, 82),
    ("Nick Singleton", "RB", 24, 26.8, 82),
    ("Jaydon Blue", "RB", 24, 26.4, 82),
    ("Chig Okonkwo", "TE", 24, 26.0, 82),
    ("Kenyon Sadiq", "TE", 24, 25.6, 82),
    ("Bryce Lance", "WR", 24, 25.2, 82),
    ("Kaelon Black", "RB", 24, 24.8, 82),
    ("Tyrone Tracy Jr.", "RB", 24, 24.4, 82),
    ("DeVaughn Vele", "WR", 24, 23.6, 82),
    ("Kaytron Allen", "RB", 24, 23.2, 82),
    ("George Holani", "RB", 24, 22.8, 82),
    ("A.J. Barner", "TE", 24, 22.4, 82),
    ("Isaac TeSlaa", "WR", 24, 22.0, 82),
    ("Mike Washington", "RB", 24, 21.6, 82),
    ("Christian Kirk", "WR", 24, 20.8, 82),
    ("Jaylin Noel", "WR", 24, 20.4, 82),
    ("Darren Waller", "TE", 24, 20.0, 82),
]



# ---------------------------------------------------------------------------
# MLB — pro (name, pos, age, skill, health)
# ---------------------------------------------------------------------------

MLB_RAW: list[tuple[str, str, int, int, int]] = [
    ("William Contreras", "C", 27, 56.6, 85),
    ("Adley Rutschman", "C", 27, 15, 78),
    ("Cal Raleigh", "C", 29, 83.1, 85),
    ("Salvador Perez", "C", 35, 15, 78),
    ("J.T. Realmuto", "C", 34, 15, 72),
    ("Logan O'Hoppe", "C", 25, 15, 78),
    ("Shohei Ohtani", "DH", 31, 99.0, 82),
    ("Aaron Judge", "OF", 33, 98.5, 82),
    ("Juan Soto", "OF", 27, 96.9, 88),
    ("Bobby Witt Jr.", "SS", 25, 97.9, 90),
    ("Jose Ramirez", "3B", 33, 95.3, 88),
    ("Mookie Betts", "SS", 33, 63.5, 82),
    ("Ronald Acuna Jr.", "OF", 28, 97.4, 68),
    ("Gunnar Henderson", "SS", 24, 91.6, 88),
    ("Vladimir Guerrero Jr.", "1B", 27, 94.8, 88),
    ("Freddie Freeman", "1B", 36, 81.0, 82),
    ("Yordan Alvarez", "DH", 28, 90.5, 70),
    ("Kyle Tucker", "OF", 28, 92.6, 85),
    ("Paul Skenes", "SP", 23, 93.7, 85),
    ("Tarik Skubal", "SP", 28, 95.8, 88),
    ("Zack Wheeler", "SP", 35, 51.3, 82),
    ("Gerrit Cole", "SP", 35, 20.0, 65),
    ("Corbin Burnes", "SP", 31, 15, 85),
    ("Spencer Strider", "SP", 27, 15, 60),
    ("Mason Miller", "RP", 27, 64.5, 75),
    ("Corbin Carroll", "OF", 25, 94.2, 82),
    ("Julio Rodriguez", "OF", 25, 93.2, 85),
    ("Elly De La Cruz", "SS", 23, 96.3, 85),
    ("Matt Olson", "1B", 32, 72.0, 88),
    ("Francisco Lindor", "SS", 32, 88.4, 88),
    ("Trea Turner", "SS", 33, 85.2, 85),
    ("Manny Machado", "3B", 33, 77.8, 82),
    ("Rafael Devers", "3B", 29, 68.8, 80),
    ("Austin Riley", "3B", 28, 79.4, 80),
    ("Jackson Chourio", "OF", 22, 89.5, 85),
    ("James Wood", "OF", 23, 87.9, 85),
    ("Jackson Merrill", "OF", 22, 81.5, 85),
    ("Riley Greene", "OF", 25, 66.1, 82),
    ("Bryce Harper", "1B", 33, 75.1, 72),
    ("Pete Alonso", "1B", 31, 83.6, 85),
    ("Ketel Marte", "2B", 32, 84.7, 78),
    ("Marcus Semien", "2B", 35, 15, 88),
    ("Jazz Chisholm Jr.", "2B", 28, 82.0, 75),
    ("Ozzie Albies", "2B", 28, 15, 78),
    ("Jose Altuve", "2B", 35, 59.8, 82),
    ("CJ Abrams", "SS", 25, 73.0, 85),
    ("Bo Bichette", "SS", 27, 74.1, 75),
    ("Xander Bogaerts", "SS", 33, 15, 78),
    ("Anthony Volpe", "SS", 24, 15, 85),
    ("Wyatt Langford", "OF", 23, 85.7, 80),
    ("Steven Kwan", "OF", 27, 23.7, 88),
    ("Ian Happ", "OF", 31, 49.7, 85),
    ("Christian Yelich", "OF", 33, 52.9, 72),
    ("George Springer", "OF", 36, 59.2, 75),
    ("Teoscar Hernandez", "OF", 33, 61.4, 82),
    ("Anthony Santander", "OF", 31, 15, 82),
    ("Michael Harris II", "OF", 24, 78.3, 78),
    ("Nolan Arenado", "3B", 34, 15, 82),
    ("Alex Bregman", "3B", 31, 44.4, 78),
    ("Yoshinobu Yamamoto", "SP", 27, 80.4, 82),
    ("Hunter Greene", "SP", 26, 72.5, 75),
    ("Dylan Cease", "SP", 30, 53.4, 85),
    ("Max Fried", "SP", 32, 77.3, 85),
    ("Framber Valdez", "SP", 32, 62.9, 85),
    ("Logan Gilbert", "SP", 28, 87.3, 85),
    ("Chris Sale", "SP", 37, 69.8, 65),
    ("Ranger Suarez", "SP", 30, 15, 80),
    ("Sonny Gray", "SP", 36, 25.8, 78),
    ("Kevin Gausman", "SP", 35, 29.5, 85),
    ("Blake Snell", "SP", 33, 73.6, 72),
    ("Freddy Peralta", "SP", 29, 42.8, 82),
    ("Josh Hader", "RP", 31, 62.4, 85),
    ("Edwin Diaz", "RP", 31, 60.8, 78),
    ("Felix Bautista", "RP", 30, 15, 65),
    ("Devin Williams", "RP", 30, 49.2, 78),
    ("Ryan Helsley", "RP", 31, 31.1, 80),
    ("Raisel Iglesias", "RP", 35, 24.2, 82),
    ("Camilo Doval", "RP", 28, 15, 78),
    ("Byron Buxton", "OF", 32, 52.3, 55),
    ("Luis Robert Jr.", "OF", 28, 56.1, 65),
    ("Randy Arozarena", "OF", 30, 34.8, 78),
    ("Jarren Duran", "OF", 29, 79.9, 82),
    ("Brenton Doyle", "OF", 27, 38.6, 82),
    ("Lawrence Butler", "OF", 25, 15, 80),
    ("Colton Cowser", "OF", 25, 15, 80),
    ("Jasson Dominguez", "OF", 22, 15, 78),
    ("Ceddanne Rafaela", "OF", 25, 26.9, 85),
    ("Jung Hoo Lee", "OF", 27, 37.5, 78),
    ("Spencer Torkelson", "1B", 26, 15, 82),
    ("Christian Walker", "1B", 34, 15, 82),
    ("Josh Naylor", "1B", 28, 60.3, 82),
    ("Triston Casas", "1B", 26, 15, 72),
    ("Nathaniel Lowe", "1B", 30, 15, 82),
    ("Gleyber Torres", "2B", 28, 15, 80),
    ("Brice Turang", "2B", 25, 74.6, 85),
    ("Andres Gimenez", "2B", 27, 15, 82),
    ("Luis Arraez", "2B", 28, 15, 88),
    ("Willy Adames", "SS", 29, 40.1, 85),
    ("Ha-Seong Kim", "SS", 30, 15, 78),
    ("Dansby Swanson", "SS", 31, 15, 78),
    ("Oneil Cruz", "SS", 26, 67.7, 70),
    ("Jordan Westburg", "3B", 26, 47.6, 78),
    ("Junior Caminero", "3B", 22, 86.8, 82),
    ("Max Muncy", "3B", 35, 20.5, 72),
    ("Ryan McMahon", "3B", 30, 15, 82),
    ("Shane Bieber", "SP", 30, 15, 65),
    ("Jack Flaherty", "SP", 29, 15, 75),
    ("Aaron Nola", "SP", 32, 15, 82),
    ("Zac Gallen", "SP", 30, 15, 82),
    ("Cristopher Sanchez", "SP", 28, 86.3, 85),
    ("Joe Ryan", "SP", 29, 65.1, 85),
    ("Garrett Crochet", "SP", 26, 88.9, 80),
    ("MacKenzie Gore", "SP", 26, 15, 82),
    ("Bryce Miller", "SP", 26, 15, 82),
    ("Michael King", "SP", 30, 15, 78),
    ("Jhoan Duran", "RP", 27, 54.5, 82),
    ("Andres Munoz", "RP", 25, 51.8, 80),
    ("Robert Suarez", "RP", 34, 15, 82),
    ("Kenley Jansen", "RP", 38, 15, 78),
    ("Fernando Tatis Jr.", "OF", 27, 92.1, 82),
    ("Nick Kurtz", "1B", 27, 91.0, 82),
    ("Zach Neto", "SS", 27, 90.0, 82),
    ("Kyle Schwarber", "DH", 27, 84.2, 82),
    ("Pete Crow-Armstrong", "OF", 27, 82.6, 82),
    ("Bryan Woo", "SP", 27, 78.9, 82),
    ("George Kirby", "SP", 27, 76.7, 82),
    ("Brent Rooker", "OF", 27, 76.2, 82),
    ("Jacob deGrom", "SP", 27, 75.7, 82),
    ("Roman Anthony", "OF", 27, 71.4, 82),
    ("Corey Seager", "SS", 27, 70.9, 82),
    ("Seiya Suzuki", "OF", 27, 70.4, 82),
    ("Jeremy Pena", "SS", 27, 69.3, 82),
    ("Hunter Brown", "SP", 27, 68.2, 82),
    ("Cole Ragans", "SP", 27, 67.2, 82),
    ("Geraldo Perdomo", "SS", 27, 66.7, 82),
    ("Cody Bellinger", "OF", 27, 65.6, 82),
    ("Logan Webb", "SP", 27, 64.0, 82),
    ("Tyler Soderstrom", "1B", 27, 61.9, 82),
    ("Dylan Crews", "OF", 27, 58.7, 82),
    ("Aroldis Chapman", "RP", 27, 58.2, 82),
    ("Trevor Story", "SS", 27, 57.6, 82),
    ("Jacob Wilson", "SS", 27, 57.1, 82),
    ("Cade Smith", "RP", 27, 55.5, 82),
    ("Spencer Schwellenbach", "SP", 27, 55.0, 82),
    ("Nico Hoerner", "2B", 27, 53.9, 82),
    ("Maikel Garcia", "3B", 27, 50.8, 82),
    ("Mike Trout", "OF", 27, 50.2, 82),
    ("Michael Busch", "1B", 27, 48.6, 82),
    ("Jacob Misiorowski", "SP", 27, 48.1, 82),
    ("Ben Rice", "C", 27, 47.0, 82),
    ("Kyle Bradish", "SP", 27, 46.5, 82),
    ("Willson Contreras", "1B", 27, 46.0, 82),
    ("Drew Rasmussen", "SP", 27, 45.4, 82),
    ("Vinnie Pasquantino", "1B", 27, 44.9, 82),
    ("Alec Bohm", "3B", 27, 43.9, 82),
    ("Jonathan Aranda", "1B", 27, 43.3, 82),
    ("David Bednar", "RP", 27, 42.3, 82),
    ("Isaac Paredes", "3B", 27, 41.7, 82),
    ("Eury Perez", "SP", 27, 41.2, 82),
    ("Bryan Reynolds", "OF", 27, 40.7, 82),
    ("Jesus Luzardo", "SP", 27, 39.6, 82),
    ("Jo Adell", "OF", 27, 39.1, 82),
    ("Jac Caglianone", "OF", 27, 38.0, 82),
    ("Joe Musgrove", "SP", 27, 37.0, 82),
    ("Jeff Hoffman", "RP", 27, 36.4, 82),
    ("Nolan McLean", "SP", 27, 35.9, 82),
    ("Alec Burleson", "OF", 27, 35.4, 82),
    ("Gavin Williams", "SP", 27, 34.3, 82),
    ("Griffin Jax", "RP", 27, 33.8, 82),
    ("Agustin Ramirez", "C", 27, 33.3, 82),
    ("Ezequiel Tovar", "SS", 27, 32.7, 82),
    ("Tanner Bibee", "SP", 27, 32.2, 82),
    ("Xavier Edwards", "SS", 27, 31.7, 82),
    ("Andy Pages", "OF", 27, 30.6, 82),
    ("Nick Pivetta", "SP", 27, 30.1, 82),
    ("Yandy Diaz", "1B", 27, 29.0, 82),
    ("Shea Langeliers", "C", 27, 28.5, 82),
    ("Luke Keaschall", "2B", 27, 28.0, 82),
    ("Brandon Lowe", "2B", 27, 27.4, 82),
    ("Matt Chapman", "3B", 27, 26.4, 82),
    ("Marcell Ozuna", "DH", 27, 25.3, 82),
    ("Josh Lowe", "OF", 27, 24.8, 82),
    ("Jackson Holliday", "2B", 27, 23.2, 82),
    ("Trevor Megill", "RP", 27, 22.7, 82),
    ("Kyle Stowers", "OF", 27, 22.1, 82),
    ("Brandon Nimmo", "OF", 27, 21.6, 82),
    ("Tyler Glasnow", "SP", 27, 21.1, 82),
]


# ---------------------------------------------------------------------------
# NHL — pro (name, pos, age, skill, health)
# ---------------------------------------------------------------------------

NHL_RAW: list[tuple[str, str, int, int, int]] = [
    ("Connor McDavid", "C", 29, 99.0, 85),
    ("Nathan MacKinnon", "C", 30, 98.7, 85),
    ("Auston Matthews", "C", 28, 93.9, 78),
    ("Leon Draisaitl", "C", 30, 97.7, 88),
    ("Jack Hughes", "C", 24, 93.6, 78),
    ("Connor Bedard", "C", 20, 78.7, 82),
    ("Sidney Crosby", "C", 38, 85.0, 82),
    ("Jack Eichel", "C", 29, 92.3, 78),
    ("Aleksander Barkov", "C", 30, 87.3, 75),
    ("Elias Pettersson", "C", 27, 55.9, 78),
    ("Tim Stutzle", "C", 23, 15, 85),
    ("Wyatt Johnston", "C", 22, 94.2, 88),
    ("Matty Beniers", "C", 22, 15, 82),
    ("Macklin Celebrini", "C", 19, 98.0, 82),
    ("John Tavares", "C", 35, 73.3, 82),
    ("Sebastian Aho", "C", 28, 68.9, 85),
    ("Nico Hischier", "C", 26, 68.5, 82),
    ("Steven Stamkos", "C", 35, 67.6, 75),
    ("Brayden Point", "C", 29, 80.0, 78),
    ("Dylan Larkin", "C", 28, 77.7, 82),
    ("Nazem Kadri", "C", 34, 63.8, 82),
    ("Tage Thompson", "C", 28, 89.5, 78),
    ("Trevor Zegras", "C", 24, 59.7, 72),
    ("Kirby Dach", "C", 24, 15, 68),
    ("Bo Horvat", "C", 30, 72.7, 82),
    ("Barrett Hayton", "C", 25, 15, 82),
    ("Sam Bennett", "C", 29, 67.3, 78),
    ("Mark Scheifele", "C", 32, 89.2, 80),
    ("Adam Fantilli", "C", 21, 80.6, 82),
    ("Nick Suzuki", "C", 26, 94.6, 88),
    ("Igor Shesterkin", "G", 29, 86.0, 85),
    ("Connor Hellebuyck", "G", 32, 90.8, 88),
    ("Juuse Saros", "G", 30, 39.4, 78),
    ("Jake Oettinger", "G", 27, 86.3, 85),
    ("Thatcher Demko", "G", 29, 15, 65),
    ("Stuart Skinner", "G", 26, 15, 82),
    ("Ilya Sorokin", "G", 30, 90.4, 80),
    ("Logan Thompson", "G", 28, 91.1, 78),
    ("Andrei Vasilevskiy", "G", 31, 95.2, 78),
    ("Darcy Kuemper", "G", 35, 27.0, 70),
    ("Jacob Markstrom", "G", 35, 74.3, 78),
    ("Linus Ullmark", "G", 32, 51.4, 75),
    ("Joey Daccord", "G", 28, 15, 82),
    ("Filip Gustavsson", "G", 27, 15, 82),
    ("Sergei Bobrovsky", "G", 37, 61.9, 78),
    ("Karel Vejmelka", "G", 29, 62.2, 80),
    ("Spencer Knight", "G", 24, 44.7, 75),
    ("Cale Makar", "D", 27, 96.8, 82),
    ("Nikita Kucherov", "RW", 32, 98.4, 85),
    ("David Pastrnak", "RW", 29, 97.4, 88),
    ("Kirill Kaprizov", "LW", 28, 97.1, 82),
    ("Quinn Hughes", "D", 26, 95.5, 85),
    ("Mikko Rantanen", "RW", 29, 92.0, 85),
    ("Artemi Panarin", "LW", 33, 84.7, 85),
    ("Matthew Tkachuk", "LW", 27, 91.7, 72),
    ("Brady Tkachuk", "LW", 26, 93.0, 82),
    ("William Nylander", "RW", 29, 85.4, 88),
    ("Mitch Marner", "RW", 28, 83.8, 85),
    ("Adam Fox", "D", 27, 74.9, 85),
    ("Roman Josi", "D", 35, 69.2, 82),
    ("Victor Hedman", "D", 34, 62.8, 78),
    ("Zach Werenski", "D", 28, 95.8, 82),
    ("Rasmus Dahlin", "D", 25, 86.9, 85),
    ("Miro Heiskanen", "D", 26, 71.1, 80),
    ("Clayton Keller", "RW", 27, 85.7, 82),
    ("Jason Robertson", "LW", 26, 96.5, 85),
    ("Sam Reinhart", "RW", 29, 87.6, 88),
    ("Seth Jarvis", "RW", 23, 15, 85),
    ("Jesper Bratt", "LW", 27, 77.1, 88),
    ("Filip Forsberg", "LW", 31, 78.1, 82),
    ("Charlie McAvoy", "D", 27, 57.1, 65),
    ("Moritz Seider", "D", 24, 75.2, 88),
    ("Evan Bouchard", "D", 26, 92.7, 85),
    ("Noah Dobson", "D", 25, 52.4, 85),
    ("Devon Toews", "D", 31, 15, 82),
    ("Josh Morrissey", "D", 30, 52.7, 85),
    ("Shea Theodore", "D", 30, 51.7, 78),
    ("Aaron Ekblad", "D", 29, 15, 75),
    ("Alex Ovechkin", "LW", 40, 67.0, 82),
    ("Nikolaj Ehlers", "LW", 29, 65.4, 78),
    ("Kyle Connor", "LW", 28, 89.8, 85),
    ("Drew Doughty", "D", 35, 15, 75),
    ("Patrick Kane", "RW", 36, 44.4, 68),
    ("Brad Marchand", "LW", 37, 58.1, 78),
    ("Alex DeBrincat", "LW", 27, 84.1, 80),
    ("Cutter Gauthier", "LW", 21, 90.1, 82),
    ("Owen Power", "D", 22, 15, 85),
    ("Luke Hughes", "D", 21, 38.1, 82),
    ("Jared McCann", "LW", 29, 15, 82),
    ("Anders Lee", "LW", 35, 31.1, 82),
    ("Filip Zadina", "LW", 25, 15, 75),
    ("Andrei Svechnikov", "LW", 25, 65.7, 75),
    ("Jake Guentzel", "LW", 31, 88.2, 78),
    ("Matthew Boldy", "LW", 24, 15, 85),
    ("Brandon Hagel", "LW", 27, 87.9, 88),
    ("Jordan Kyrou", "RW", 27, 60.3, 82),
    ("Tyler Bertuzzi", "LW", 30, 29.2, 78),
    ("Vasily Podkolzin", "RW", 24, 15, 78),
    ("Cole Caufield", "RW", 24, 93.3, 82),
    ("Zach Hyman", "RW", 33, 71.7, 78),
    ("Juraj Slafkovsky", "LW", 21, 83.1, 82),
    ("Lane Hutson", "D", 21, 91.4, 82),
    ("Jake Sanderson", "D", 23, 79.3, 85),
    ("K'Andre Miller", "D", 25, 22.5, 85),
    ("Ivan Provorov", "D", 28, 15, 85),
    ("Jaccob Slavin", "D", 31, 15, 88),
    ("Brandon Montour", "D", 30, 47.6, 82),
    ("Jared Spurgeon", "D", 35, 15, 75),
    ("Alex Pietrangelo", "D", 35, 15, 65),
    ("MacKenzie Weegar", "D", 31, 47.9, 88),
    ("Vince Dunn", "D", 28, 45.7, 85),
    ("Rasmus Andersson", "D", 28, 38.7, 85),
    ("Erik Karlsson", "D", 35, 69.5, 65),
]


# ---------------------------------------------------------------------------
# CBB — college (name, pos, class_year 1-4, skill, health)
# ---------------------------------------------------------------------------

CBB_RAW: list[tuple[str, str, int, int, int]] = [
    # ---- Centers (restored -- accidentally caught by an NFL-Center-position
    # removal regex that also matched CBB's "C" position code) ----
    ("Flory Bidunga", "C", 2, 84, 85),
    ("Alex Condon", "C", 3, 87, 85),
    ("Aaron Bradshaw", "C", 2, 74, 78),
    ("Assane Diop", "C", 2, 66, 78),
    ("Malachi Moreno", "C", 1, 68, 80),
    ("Johann Grunloh", "C", 2, 72, 80),
    # ---- Elite (89-96) ----
    ("JT Toppin", "PF", 3, 90, 85),
    # ---- Quality (74-88) ----
    ("Tahaad Pettiford", "PG", 2, 86, 82),
    ("Boogie Fland", "PG", 2, 85, 78),
    ("PJ Haggerty", "SG", 3, 82, 80),
    ("Jasper Johnson", "SG", 1, 80, 80),
    ("Tyler Betsey", "SF", 2, 80, 80),
    ("Donovan Dent", "PG", 3, 80, 82),
    ("Cayden Boozer", "PG", 1, 90, 82),
    ("Ian Jackson", "SG", 2, 76, 80),
    ("Karter Knox", "SG", 1, 76, 80),
    ("Miles Byrd", "SG", 4, 72, 82),
    ("Solo Ball", "SG", 3, 74, 82),
    ("Trey Green", "PG", 1, 75, 80),
    # ---- Depth / role players (55-78) ----
    ("Chance Westry", "SG", 2, 66, 78),
    ("Braylon Mullins", "SG", 1, 68, 82),
    ("Jerry Easter II", "SG", 1, 68, 80),
    # ---- 2026-27 incoming class / transfer portal backfill ----
    ("Tyran Stokes", "SF", 1, 95, 85),
    ("Jordan Smith", "PG", 1, 88, 84),
    ("Caleb Holt", "SG", 1, 88, 82),
    ("Jason Crowe", "PG", 1, 84, 82),
    ("Cameron Williams", "PF", 1, 82, 82),
    ("Milan Momcilovic", "PF", 3, 80, 82),
    ("John Blackwell", "SG", 3, 79, 82),
    ("Donnie Freeman", "PF", 3, 79, 82),
    ("Jack Burton", "SF", 4, 78, 78),
    ("Quentin Coleman", "SG", 1, 78, 80),
    ("Jaxon Richardson", "SF", 1, 77, 80),
    ("Juke Harris", "SG", 2, 82, 80),
    ("Toni Bryant", "PF", 1, 76, 80),
    ("Tylen Riley", "PG", 4, 76, 82),
    ("Taylen Kinney", "SG", 1, 75, 80),
    ("Dra Gibbs-Lawhorn", "SG", 4, 75, 80),
    ("Cameron Holmes", "PF", 1, 74, 78),
    ("Jamier Jones", "SG", 2, 74, 80),
    # ---- 2026-27 additional backfill (returning stars / transfers) ----
    ("Thomas Haugh", "PF", 4, 97, 85),
    ("Jeremy Fears Jr.", "PG", 3, 93, 85),
    ("Markus Burton", "PG", 4, 83, 82),
    ("Urban Klavzar", "SG", 2, 78, 82),
    ("Isaiah Brown", "SF", 2, 77, 82),
    ("Tyler Tanner", "PG", 3, 86, 82),
    ("Chance Mallory", "PG", 2, 75, 80),
    ("Sam Lewis", "SG", 3, 73, 80),
    ("Thijs de Ridder", "SF", 3, 73, 82),
    ("CJ Ingram", "SF", 2, 68, 82),
    ("Alex Lloyd", "PG", 1, 65, 80),
]


# ---------------------------------------------------------------------------
# CFB — college (name, pos, class_year 1-4, skill, health)
# ---------------------------------------------------------------------------

CFB_RAW: list[tuple[str, str, int, int, int]] = [
    ("Jeremiah Smith", "WR", 3, 99.0, 88),
    ("Arch Manning", "QB", 2, 88.5, 82),
    ("LaNorris Sellers", "QB", 2, 15, 85),
    ("Julian Sayin", "QB", 2, 75.3, 82),
    ("DJ Lagway", "QB", 2, 15, 75),
    ("Dante Moore", "QB", 2, 97.7, 82),
    ("Dylan Raiola", "QB", 2, 15, 82),
    ("Sam Leavitt", "QB", 3, 34.5, 85),
    ("Avery Johnson", "QB", 4, 15, 85),
    ("Rocco Becht", "QB", 4, 15, 84),
    ("CJ Baxter", "RB", 3, 15, 78),
    ("Makhi Hughes", "RB", 3, 15, 82),
    ("Nyck Harbor", "WR", 4, 15, 82),
    ("Duce Robinson", "WR", 3, 62.1, 84),
    ("Evan Stewart", "WR", 4, 15, 75),
    ("Nic Anderson", "WR", 4, 15, 75),
    ("Luke Kromenhoek", "QB", 2, 15, 82),
    ("Cutter Boley", "QB", 2, 15, 80),
    ("Marcel Reed", "QB", 2, 15, 82),
    ("Noah Fifita", "QB", 4, 15, 82),
    ("Demond Williams Jr.", "QB", 2, 15, 85),
    ("Bryce Underwood", "QB", 1, 15, 82),
    ("Air Noland", "QB", 1, 15, 80),
    ("Husan Longstreet", "QB", 1, 15, 82),
    ("Justice Haynes", "RB", 2, 15, 82),
    ("Darius Taylor", "RB", 3, 15, 82),
    ("Quintrevion Wisner", "RB", 3, 15, 82),
    ("Roderick Robinson II", "RB", 3, 15, 82),
    ("Nate Frazier", "RB", 2, 15, 82),
    ("Jerrick Gibson", "RB", 1, 15, 82),
    ("Rueben Owens II", "RB", 2, 15, 80),
    ("Eric Singleton Jr.", "WR", 3, 15, 82),
    ("Winston Watkins Jr.", "WR", 3, 15, 80),
    ("Vernell Brown III", "WR", 2, 15, 82),
    ("Dakorien Moore", "WR", 1, 15, 82),
    ("Chris Henry Jr.", "WR", 2, 15, 78),
    ("Cam Coleman", "WR", 2, 84.5, 85),
    ("Ryan Wingo", "WR", 2, 15, 80),
    ("Rico Flores Jr.", "WR", 2, 15, 82),
    ("Jaime Ffrench", "WR", 4, 15, 80),
    ("Walker Lyons", "TE", 3, 15, 82),
    ("C.J. Carr", "QB", 3, 76.6, 85),
    ("Darian Mensah", "QB", 3, 83.2, 82),
    ("Ahmad Hardy", "RB", 3, 67.4, 85),
    ("John Mateer", "QB", 4, 15, 78),
    ("Trinidad Chambliss", "QB", 4, 96.4, 82),
    ("Josh Hoover", "QB", 4, 15, 82),
    ("Gunner Stockton", "QB", 3, 15, 82),
    ("Kewan Lacy", "RB", 3, 89.8, 82),
    ("Jayden Maiava", "QB", 4, 85.8, 80),
    ("Faizon Brandon", "QB", 1, 15, 82),
    ("Mark Fletcher", "RB", 2, 74.0, 80),
    ("Savion Hiter", "RB", 1, 15, 82),
    ("Keelon Russell", "QB", 2, 15, 82),
    ("EJ Crowell", "RB", 1, 15, 82),
    ("Malachi Toney", "WR", 2, 95.0, 82),
    ("Kevin Jennings", "QB", 3, 66.1, 82),
    ("KJ Duff", "WR", 3, 47.6, 82),
    ("Mario Craver", "WR", 3, 41.1, 82),
    ("Caleb Hawkins", "RB", 2, 39.8, 82),
    ("Jadan Baugh", "RB", 2, 38.4, 82),
    ("LJ Martin", "RB", 3, 26.6, 82),
    ("Jamari Johnson", "TE", 3, 24.0, 82),
    ("DeSean Bishop", "RB", 3, 21.3, 82),
    ("Braylon Staley", "WR", 2, 20.0, 82),
]


# ---------------------------------------------------------------------------
# Pool building + cross-sport normalization
# ---------------------------------------------------------------------------


def _build_pro(sport: str, raw: list[tuple[str, str, int, int, int]]) -> list[Player]:
    return [Player(name, sport, pos, age, None, skill, health) for name, pos, age, skill, health in raw]


def _build_college(sport: str, raw: list[tuple[str, str, int, int, int]]) -> list[Player]:
    return [
        Player(name, sport, pos, None, class_year, skill, health)
        for name, pos, class_year, skill, health in raw
    ]


def _build_nba() -> list[Player]:
    # Reuse the existing NBA prototype's data instead of re-typing it. Trim
    # to keep pool depth roughly in line with the other five sports.
    trimmed = NBA_PLAYERS_RAW[:120]
    return [Player(name, "NBA", pos, age, None, skill, health) for name, pos, age, skill, health in trimmed]


def normalize_pool(players: list[Player]) -> None:
    """Percentile-rank each player within their own sport's pool, then map
    that standing onto a shared 1-99 `draft_value` scale.

    This is the step that makes cross-sport comparison meaningful: judge a
    player against their own sport's peers first (percentile rank), then
    convert that standing into a number that means the same thing across
    sports. Percentile rank (rather than z-score) keeps one sport's outlier
    ratings from dominating the shared board — a sport can only ever
    contribute its true proportional share of the combined top tier,
    regardless of how spread out or clustered its raw skill numbers happen
    to be. Ties get averaged ranks so equal scores land on equal percentiles.
    """
    n = len(players)
    if n == 0:
        return
    if n == 1:
        players[0].draft_value = 99.0
        return
    ordered = sorted(players, key=lambda p: p.score)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and ordered[j + 1].score == ordered[i].score:
            j += 1
        percentile = ((i + j) / 2) / (n - 1)
        draft_value = round(1.0 + percentile * 98.0, 1)
        for k in range(i, j + 1):
            ordered[k].draft_value = draft_value
        i = j + 1


def build_pool() -> list[Player]:
    sport_pools = {
        "NFL": _build_pro("NFL", NFL_RAW),
        "MLB": _build_pro("MLB", MLB_RAW),
        "NHL": _build_pro("NHL", NHL_RAW),
        "NBA": _build_nba(),
        "CBB": _build_college("CBB", CBB_RAW),
        "CFB": _build_college("CFB", CFB_RAW),
    }
    pool: list[Player] = []
    for sport in SPORTS:
        players = sport_pools[sport]
        normalize_pool(players)
        _assign_pos_ranks(players)
        _assign_last_value(players)
        pool.extend(players)
    pool.sort(key=lambda p: p.draft_value, reverse=True)
    return pool


def _assign_last_value(players: list[Player]) -> None:
    """Value column: real last-season standard-scoring points, normalized to
    points-per-game and percentile-ranked within the sport so it's
    comparable across sports (accounts for games played and how much scoring
    that sport's format produces). Falls back to draft_value for players with
    no real last-season data on file (see LAST_SEASON_STATS) -- an honest
    stand-in rather than a fabricated point total.

    Real-data coverage varies wildly by sport (NFL has it for nearly the
    whole pool; MLB/NHL/NBA only for a handful of anchors; CBB/CFB none at
    all). Percentile-ranking the real-data players and the fallback players
    as two SEPARATE pools -- as this used to do -- means each sub-pool
    averages out to ~50 on its own, but a sport that's mostly real data
    (NFL) ends up combining "50-average, wide range" with a small
    "50-average" tail, while a sport that's mostly fallback (MLB/NHL/NBA)
    combines a tiny top-heavy real slice with a huge fallback tail --
    dragging different sports' overall averages apart even though nothing
    about the players' actual value differs. That's what produced NFL
    reading as scoring noticeably lower than other sports despite no real
    difference in quality. Fixed by ranking every player in the sport in
    ONE combined order (real-data players first, ranked by ppg among
    themselves; fallback players after, ranked by draft_value among
    themselves) and computing a single percentile pass across that whole
    list -- so every sport's Value column averages to the same ~50
    regardless of how much real last-season data happens to be on file for
    it.
    """
    stats_by_norm = {_normalize_name(n): v for n, v in LAST_SEASON_STATS.items()}

    def sort_key(p: Player) -> tuple[int, float]:
        stat = LAST_SEASON_STATS.get(p.name) or stats_by_norm.get(_normalize_name(p.name))
        if stat and stat[1] > 0:
            return (1, stat[0] / stat[1])
        return (0, p.draft_value)

    ordered = sorted(players, key=sort_key)
    n = len(ordered)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and sort_key(ordered[j + 1]) == sort_key(ordered[i]):
            j += 1
        percentile = ((i + j) / 2) / (n - 1) if n > 1 else 1.0
        value = round(1.0 + percentile * 98.0, 1)
        for k in range(i, j + 1):
            ordered[k].last_value = value
        i = j + 1


def _assign_pos_ranks(players: list[Player]) -> None:
    """Position rank (e.g. "RB4") within this sport's own pool, highest
    score first. This is the number shown to the user in place of the old
    synthetic Skill number -- for NFL it's backed by real expert-consensus
    fantasy rankings (see NFL_RAW), not anything computed or guessed."""
    by_pos: dict[str, list[Player]] = {}
    for p in players:
        by_pos.setdefault(p.pos, []).append(p)
    for pos_group in by_pos.values():
        pos_group.sort(key=lambda p: p.score, reverse=True)
        for i, p in enumerate(pos_group, start=1):
            p.pos_rank = i


# ---------------------------------------------------------------------------
# Draft mechanics
# ---------------------------------------------------------------------------

TEAM_NAMES: list[str] = [
    "You",
    "Bruner",
    "Bot Ace",
    "Bot Ranger",
    "Bot Comet",
    "Bot Titan",
    "Bot Nova",
    "Bot Vortex",
]
HUMAN_TEAMS = {"You", "Bruner"}
ROUNDS = 30
ROSTER_SIZE = ROUNDS  # 30 flat roster spots per team; "starters" (10 of 30)
                       # is a future lineup-setting feature, not modeled here.


def build_snake_order(teams: list[str], rounds: int) -> list[str]:
    order: list[str] = []
    for r in range(rounds):
        order.extend(teams if r % 2 == 0 else list(reversed(teams)))
    return order


def ai_pick(available: list[Player]) -> Player:
    """Best player available with small noise among the top 3, weighted by
    draft_value squared so the top-ranked player is clearly favored while
    still allowing some draft-day noise."""
    top = available[:3]
    weights = [max(p.draft_value, 1.0) ** 2 for p in top]
    return random.choices(top, weights=weights, k=1)[0]


def resolve_pick(available: list[Player], query: str) -> Player | None:
    q = query.strip().lower()
    if not q:
        return None
    matches = [p for p in available if q in p.name.lower()]
    if len(matches) == 1:
        return matches[0]
    exact = [p for p in matches if p.name.lower() == q]
    if len(exact) == 1:
        return exact[0]
    return None


# ---------------------------------------------------------------------------
# CLI smoke test
# ---------------------------------------------------------------------------


def _cli_smoke_test() -> None:
    pool = build_pool()
    print(f"Total pool: {len(pool)} players")
    for sport in SPORTS:
        n = sum(1 for p in pool if p.sport == sport)
        print(f"  {sport}: {n}")
    print("\nTop 20 combined draft board:")
    for i, p in enumerate(pool[:20], start=1):
        print(f" {i:>2}. {p.name:<24} {p.sport:<4} {p.pos:<4} draft_value {p.draft_value:5.1f}")

    teams = TEAM_NAMES.copy()
    random.shuffle(teams)
    order = build_snake_order(teams, ROUNDS)
    print(f"\nSnake order (first 8 picks): {order[:8]}")
    print(f"Total picks: {len(order)}")


if __name__ == "__main__":
    _cli_smoke_test()
