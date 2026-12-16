---
title: Who Owns the Sky Wins the Ground
author: Enzo Lombardi
published: 3 days ago
published_raw: 3 days ago
original_url: https://medium.com/@enzo-lombardi/who-owns-the-sky-wins-the-ground-ab7a2eb2b469
reading_time: 14 min read
medium_post_id: ab7a2eb2b469
source: '80 Practical Ways to Use Hermes Agent: From Personal Automation to Developer Workflows | Parvez Mohammed @ Techlatest.net (Sat, 12 Dec 2026 05:10:00 +0000 (UTC))'
source_file: articles/who-owns-the-sky-wins-the-ground-ab7a2eb2b469.md
content_sha256: 00eb453afc90a41e9c43d1de1492ddb87ee622d789f4ed338edf3539c5fa2be7
type: article
concepts:
- Lanchester Square Law
- Air Superiority
- Fighter Command
- Air Power
- Simulation
- Wargame
- Luftwaffe
- Battle of Britain
tags:
- medium-article
processing_version: vault-corrected-v1
---
# Who Owns the Sky Wins the Ground


> A simulation of air superiority, from Lanchester’s square law to the radar that defended Britain

In the summer of 1940 the Luftwaffe set out to destroy RAF Fighter Command with substantially more aircraft than Fighter Command had, and it failed. By the arithmetic of air combat, it should not have. The most famous equation in military operations research was written about aeroplanes: Frederick Lanchester, an English engineer who had built cars and worked out how a wing produces lift, published *Aircraft in Warfare* in 1916, when military flying was barely a decade old. Buried in it is the argument that has carried his name ever since: when every combatant can shoot at every enemy, a force’s strength grows with the square of its size. Lanchester was thinking about squadrons, and about why a commander who could bring more aircraft to one place at one time would win out of all proportion to the numbers.

Owning the sky was never the Luftwaffe’s real goal, and it is never anyone’s. NATO defines air superiority as the degree of dominance that lets one side’s air, land and sea forces operate at a given time and place without prohibitive interference from the enemy, and air supremacy as the stronger case in which the enemy air force can no longer interfere at all. Both definitions are about what happens on the ground, not in the air. Owning the sky is never the goal. It is the permission slip for everything else.

![Titelbild](https://miro.medium.com/v2/resize:fit:1400/1*sDmCpbOm4wiKE_UeZoA9_g.png)

Before the exception can make sense, the rule needs numbers. A small simulator can supply them: it fights two battles at once, one in the air and one on the ground, and asks how much a modest edge in aircraft is worth to an army that is otherwise evenly matched. Only then does 1940 come back, along with the two things the defender had that the square law, as usually stated, leaves out.

## Why the sky obeys the square law

Lanchester distinguished two kinds of fighting. In close combat only a front line can engage, so each extra soldier mostly waits for a turn, and strength grows in a straight line with numbers. In aimed fire, every shooter can reach every target. Losses on each side then run at a rate proportional to the size of the other side, and the quantity that stays constant through the fight is the difference of the squares. With equal quality, a force of `A` beating a force of `B` finishes with `sqrt(A² − B²)` survivors. Checked against a fighter-by-fighter simulation, [the squared advantage](https://medium.com/data-science-collective/why-numbers-win-squared-1ba126dc109b) holds to within a few percent.

Air combat is close to the purest aimed-fire case there is. There is no front line in the sky and no terrain to narrow it. Any fighter can, in principle, reach any enemy aircraft in the airspace, and every extra aircraft is at once another gun and another target for the enemy to divide its attention over. Take 140 aircraft against 100. The square law says the larger force wins with `sqrt(140² − 100²)`, about 98 aircraft left, while the smaller one is wiped out. A 40 percent edge in numbers turns into a total victory that costs the winner less than a third of its force.

That alone would make air superiority a winner-take-all contest. The interesting part is what the winner does with the aircraft it has left.

## A theatre with two battles

The square law says who wins the sky. It says nothing about what the sky buys on the ground, which is the only thing the doctrine cares about, so the model has to fight both battles at once. It has two sides, X and Y. Each has an army of 2,000 soldiers and an air force. Every day each side flies all its aircraft, splitting them between two jobs: 70 percent fly fighter sweeps to contest the sky, and 30 percent fly ground attack against the enemy army. The armies, meanwhile, grind at each other by aimed fire, and an army that loses 40 percent of its strength breaks. The daily turn looks like this:

![](https://miro.medium.com/v2/resize:fit:1400/1*JqSI5W33R_xIe8cZzlE1kg.png)

The key modelling choice is in the air battle. Only fighters shoot, but everything that flies can be shot. Each fighter has a 6 percent chance per day of downing an enemy aircraft, and the victim is picked at random from whatever the enemy has in the air, fighters and strikers alike. That is the square law at work: the side with more fighters kills more, and the side with more aircraft spreads the enemy’s kills thinner.

```rust
// Every fighter shoots at a random airborne enemy.
let k_on_y = rng.binomial(xf, P_AIR);
let (yf_lost, ys_lost) = split(k_on_y, yf, ys, rng);
let k_on_x = rng.binomial(yf, P_AIR);
let (xf_lost, xs_lost) = split(k_on_x, xf, xs, rng);
```

`split` divides a day’s kills between the enemy’s fighters and strikers in proportion to how many of each are up. Strikers that survive then face flak, a flat 2 percent loss, and each one that gets through puts 0.3 enemy soldiers out of action on average. That number is deliberately modest. Each soldier on the ground has a 1 percent chance per day of hitting an enemy, so two armies of 2,000 trade about 20 casualties a day each, and thirty strikers add only nine more. Air power in this model is not a death ray. It is a thumb on the scale.

```rust
let x_through = xs_up - rng.binomial(xs_up, P_FLAK);
let x_hits = rng.binomial(x.army, P_GROUND)
    + rng.poisson(x_through as f64 * STRIKE);
y.army = y.army.saturating_sub(x_hits);
```

## One battle, day by day

The animation below replays one battle at 140 aircraft against 100, with the armies exactly equal. The program picked a run whose length sits close to the average for that ratio, so it is a typical battle rather than a lucky one.

![](https://miro.medium.com/v2/resize:fit:1400/1*NOK3qd0-QRgjC1qS0udnKg.gif)

The first thing to notice is how little happens on the ground for the first two weeks. On day 5, X has 121 aircraft to Y’s 66, and the armies stand at 1,866 against 1,850. On day 10 the air forces are 109 against 35, and the armies 1,753 against 1,724. Y is losing the sky fast, but its strikers are still getting through, ten of them that day against X’s 33, and the ground war is close to even.

Y’s last aircraft goes down on day 19. X has 93 left, which is almost exactly the 98 that the square law predicted, minus a handful lost to flak. At that moment the armies are 1,596 against 1,485. Nothing on the ground suggests a decisive result. And yet from that day on the battle is settled, because every day X lands about 28 strikes and Y lands none. The ground war, which had been a symmetric grind, becomes a grind with a one-sided bonus, and the bonus compounds: a smaller army hits back less, which leaves the larger one larger. Army Y breaks on day 32, while X still has 1,422 soldiers.

This is the pattern the doctrine describes. The fight for the sky is fought first and decided fast, and its payoff arrives later, on the ground, after the air battle is already over.

## How much the sky is worth

One battle is an anecdote. The program fought 2,000 battles at every air ratio from 0.3 to 3, with the armies always equal, and then swept a second dimension: how much bigger Y’s army must be to cancel X’s edge in the air.

![](https://miro.medium.com/v2/resize:fit:1400/1*B56pP3KApM6A6Tr1gtsCaA.png)

The left panel is close to a step. At parity, the battle is a coin toss. With 10 percent fewer aircraft, X wins 13 percent of the time; with 10 percent more, it wins 83 percent of the time; at 20 percent more, 98 percent. A margin that would be invisible in a parade decides the war. The reason is the same compounding as in the single battle, applied twice: the square law magnifies the air edge into control of the sky, and control of the sky turns the ground battle from a balanced exchange into an unbalanced one that keeps getting more unbalanced.

The strikes tell the same story from the other side. At parity, each side delivers half of all the ground-attack sorties that get through. At 1.2 to 1, X delivers two thirds of them; at 1.5 to 1, four fifths; at 2 to 1, 88 percent. The battles also get shorter, from 40 days on average at parity to 26 at two to one, because a side that owns the sky finishes the job faster.

The right panel prices air superiority in soldiers. With equal armies, any air edge wins. When Y’s army is 10 percent larger, X needs about 1.2 times Y’s aircraft to win half the battles. A 20 percent bigger army takes an air edge of about 1.5, a 30 percent bigger army takes nearly 2, and a 40 percent bigger army takes about 2.4. Past that, in this model, no air force in the tested range is enough. The exchange rate gets worse as the air edge grows, because once the enemy’s air force is gone, extra aircraft only add strikes, and strikes are the weak part of the arithmetic. What made the first increments of air power so valuable was not the bombs but the denial: taking the enemy’s strikes away.

## Superiority is a threshold, supremacy is a plateau

That last point is where the doctrinal distinction earns its keep. The value of aircraft is concentrated around the moment the enemy loses the ability to contest the sky, which is the passage from superiority to supremacy. Before it, every aircraft matters twice, as a shooter and as a target the enemy must spread its fire over. After it, an aircraft is only a delivery vehicle. A commander who reads the left panel would spend almost anything to get from 0.9 to 1.2. A commander who reads the right panel would be wary of paying for 2.5 when 2 already does most of the work.

The model also makes clear why both sides keep flying fighters long after the outcome is visible. A side that pulls its fighters back to save them hands the sky over at once and turns a slow defeat into a fast one. In the run above, Y could not win from day 10 onward, but every day it kept contesting the air was a day its army did not face the full weight of X’s strikes.

## Fighting over the defender’s ground

The theatre model makes air superiority look like simple arithmetic: whoever has more aircraft wins. Over southern England in 1940, the side with more aircraft did not win the sky. The usual explanations are not about courage or aircraft quality. They are about two structural advantages that the defender had and the attacker did not, and both can be added to the model as switches.

The first is early warning. The Chain Home radar stations along the coast, tied into the system of filter rooms and sector controls that Hugh Dowding built at Fighter Command, told the defenders where a raid was forming and roughly how large it was. Without that, a defender has to spread its fighters over every approach on standing patrols, and only the patrol in the raid’s path meets it. With it, the defender can keep its fighters on the ground and send them where the raid actually is. In Lanchester’s terms, radar takes the defeat in detail that the square law punishes and hands it back to the attacker.

The second is the ground under the fight. A British pilot who bailed out over Kent could be flying again within days in a new aircraft. A German crew shot down over Kent was captured. Aircraft can be built in months; trained pilots take much longer, so where the pilot lands matters as much as whether the aircraft survives.

The campaign model strips the theatre down to the air war. The attacker raids every day for up to 90 days. The defender starts with 100 fighters. Both sides receive one new aircraft a day from the factories. The attacker wins if the defender falls below a quarter of its starting strength; it calls the campaign off if it falls below half its own. Without radar, the defender covers four sectors and only one patrol meets each raid. With recovered pilots, 60 percent of the defender’s losses come back.

```rust
let up = if defence.radar { def }
         else { def.div_ceil(SECTORS) };
let def_lost = rng.binomial(att, P_AIR).min(up);
let att_lost = rng.binomial(up, P_AIR).min(att);
let back = rng.binomial(def_lost, defence.recovery);
def = def - def_lost + back + PRODUCTION;
att = att - att_lost + PRODUCTION;
```

The second line is where radar works. The attacker’s whole force always fights. The defender’s loss is capped by how many of its fighters are up, and the attacker’s loss is set by how many are up to shoot at it. Without warning, the attacker meets a quarter of the defence each day, and the exchange runs four times in its favour.

![](https://miro.medium.com/v2/resize:fit:1400/1*56xJTIS_Y4wInddn4BCvPg.png)

The three curves are three different wars. Without warning, the defender loses even to an attacker half its size, because it is always fighting a quarter of itself against the whole of the enemy. With radar, the fight becomes a straight square-law exchange, and the break-even sits near 1.1 to 1: 22 percent of campaigns break the defence at parity and 58 percent at 1.1. The algebra predicts this almost exactly. If the attacker quits at half strength and the defender breaks at a quarter, conservation of `A² − D²` puts the break-even at about 1.12. With radar and recovered pilots together, the attacker needs about 1.85 to 1 to break the defence half the time, and below 1.5 to 1 it essentially never does.

None of this says the model reproduces 1940. The parameters are round numbers, not historical estimates, and the real campaign turned on many things this one leaves out, including the German decision in early September to shift the bombing from Fighter Command’s airfields to London, which gave the airfields room to recover. What it shows is the mechanism: an air force that knows where the fight is, and gets its pilots back, can hold the sky against a much larger one, and its advantage is large enough that a ratio which wins in the open loses over the defender’s ground.

## Air power as a layer in a wargame

A wargame that treats aircraft as a flat combat bonus, a few extra points on whichever hex they support, gets none of this: no threshold, no plateau, no defender holding against the odds. For a game designer, the useful output is not any single number but the shape of the decision. Air superiority gives a wargame a resource that is spent in two currencies at once. Every turn, a player divides an air force between contesting the sky and supporting the army, and the right split depends on where the air battle stands. Fight for the sky too timidly and the enemy’s strikes keep landing; fight for it too long and the army goes without support at the moment it matters.

The same Monte Carlo harness that produced the figures above, a method that [started with a game of solitaire](https://medium.com/data-science-collective/the-solitaire-game-that-started-monte-carlo-65cc7579404d), answers the designer’s two questions. As a playtester, it measures how often each side wins for a given starting ratio, which shows whether a scenario is balanced or whether a ten percent edge in counters decides it before the first turn. As an opponent, it can evaluate a split by playing a few hundred battles forward from the current position and picking the allocation that wins most often. The model also suggests which rules carry the weight: a target pool shared between fighters and strikers, a ground bonus only for strikes that get through, and, for scenarios over one side’s territory, early warning and pilot recovery as the defender’s levers. A game that has those four rules gets the threshold, the plateau and the Battle of Britain inversion without any special cases.

## What the model leaves out

Every aircraft in this model is the same aircraft, and every pilot the same pilot. Real air forces differ in quality, and quality enters the square law as a multiplier on the kill rate, which can offset a large gap in numbers. The model has no bombers distinct from fighters, so it cannot represent the escort problem, where fighters tied to slow bombers lose the freedom to fight on their own terms. It has no range: German single-engine fighters in 1940 could stay over London only a short time before fuel forced them home, which is a defender’s advantage this model does not give. It has no weather, no night, no losses from accidents, and no attacks on the enemy’s airfields or factories, which is how a real air campaign tries to break the production line rather than the aircraft in front of it.

The ground war is just as thin. Armies here do not manoeuvre, dig in, or run out of supplies, and striking aircraft only kill soldiers, while in practice much of their value lies in what they stop from moving. A model that included interdiction would probably make air superiority worth more, not less, since cutting supply is a way of slowing an army that does not depend on killing it.

What the model is for is the same thing every model of this kind is for: showing which mechanism produces which result before the detail piles up. The step in the win-rate curve comes from the square law in the air. The plateau comes from the switch from denial to delivery once the enemy’s air force is gone. The inversion over the defender’s ground comes from who decides where the fight happens and whose pilots come home.

## Why the sky is won before the ground

Air superiority looks, in the doctrine, like a description: a degree of dominance, a permission to operate. Run as a simulation, it looks more like a phase transition. Below a threshold, an air force is fighting for its life and dragging its army down with it. Above it, the enemy’s air force collapses quickly, as the square law says it must, and what remains is a long, quiet advantage on the ground that keeps compounding until the other army breaks. The decisive moment comes early and is easy to miss, because on the day the last enemy aircraft goes down the armies still look evenly matched.

The same arithmetic explains the exception. The square law rewards whoever brings more force to the point of contact, and in 1940 that was not necessarily the side with more aircraft. It was the side that knew where the point of contact would be. Lanchester wrote his equation about aeroplanes, and the most famous air battle fought after it is the case where knowing where to concentrate beat simply having more to concentrate.

The complete program, with the theatre battles, the trace behind the animation and the campaign, is in a [secret gist](https://gist.github.com/aovestdipaperino/a331c89016718a7b70c06ba558f30d00).

## Want more like this?

I write regularly about how software really works: the algorithms inside everyday tools, AI inference and agents, retrocomputing, and Rust. Follow me here [on Medium](https://enzolombardi.net) to stay updated. If this post was worth your time, a clap or a reshare helps it reach more readers.

%% Ab hier: automatisch erzeugt von vault-corrected-v1 – nicht Teil des Originalartikels %%

## Konzepte (MENTIONS)

Nur Fließtext gezählt: ohne Metadatenblock, Code, Bilder, Link-Karten, Autoren- und Werbeblöcke. „zentral“ = mindestens 2 Erwähnungen oder in einer Überschrift.

- [[concepts/lanchester-square-law|Lanchester Square Law]] – 20× (zentral) – „A simulation of air superiority, from Lanchester’s square law to the radar that defended Britain“
- [[concepts/air-superiority|Air Superiority]] – 9× (zentral) – „A simulation of air superiority, from Lanchester’s square law to the radar that defended Britain“
- [[concepts/fighter-command|Fighter Command]] – 4× (zentral) – „In the summer of 1940 the Luftwaffe set out to destroy RAF Fighter Command with substantially more aircraft than Fighter Command had, and it failed.“
- [[concepts/air-power|Air Power]] – 3× (zentral) – „Air power in this model is not a death ray.“
- [[concepts/simulation|Simulation]] – 3× (zentral) – „A simulation of air superiority, from Lanchester’s square law to the radar that defended Britain“
- [[concepts/wargame|Wargame]] – 3× (zentral) – „A wargame that treats aircraft as a flat combat bonus, a few extra points on whichever hex they support, gets none of this: no threshold, no plateau, no defender holding against the odds.“
- [[concepts/luftwaffe|Luftwaffe]] – 2× (zentral) – „In the summer of 1940 the Luftwaffe set out to destroy RAF Fighter Command with substantially more aircraft than Fighter Command had, and it failed.“
- [[concepts/battle-of-britain|Battle of Britain]] – 1× (beiläufig) – „A game that has those four rules gets the threshold, the plateau and the Battle of Britain inversion without any special cases.“

## Verwandte Artikel

### Thematisch verwandt (RELATED_TO)

- keine

### Explizite Links (LINKS_TO)

- keine

### Semantisch ähnliche Passagen (SEMANTICALLY_SIMILAR)

- keine

### Gemeinsame spezifische Konzepte (SHARES_CONCEPT)

- [[articles/10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb|10 MCP Servers That Make Me Wonder What Else AI Can Do]] – Score 0.048 – Methode `idf_weighted_jaccard_salient_concepts`
    - Konzept [[concepts/simulation|Simulation]] (IDF 1.95): hier „A simulation of air superiority, from Lanchester’s square law to the radar that defended Britain“ / dort „This one is for people interested in engineering, physics and simulations.“
