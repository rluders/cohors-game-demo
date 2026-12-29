# Rubric

Score 1 to 5. **5** better than the reference set; **4** ships as it is; **3** ships, with a known weakness; **2** needs work before it ships; **1** wrong.

| Score | Question | Look at |
|---|---|---|
| `brief` | Is it this unit of this faction? Every feature of the *Look* section is there, with the right proportions, and nothing that the brief forbids | compare |
| `silhouette` | In plain black, from all four game angles: role, facing and weapon can be told. It differs from the other units of the faction | form, bottom row |
| `form` | Large, middle and small shapes are clear and have a rhythm. No melted, doubled or floating parts, no holes, symmetry where the brief asks for it | compare, form |
| `value` | Without colour, the parts still separate. The most contrast sits where the player looks: head, upper body and weapon of a unit; roof, door and working part of a building. Quiet areas between busy ones | form, middle row |
| `materials` | Metal, leather, bone, skin, stone can be told apart by colour **and** by shine. Wear where things touch. No light or shadow painted in that fights the sun of the game | compare, form |
| `readability` | At 60 m the faction is clear, at 38 m the role. It stands out from the ground. Nothing flickers or turns to noise | game |
| `finish` | Texture sharpness, seams, stretching, smears where no picture showed the surface, edges | compare, form |

## Faction read

| | Human Dominion | Orc Clans |
|---|---|---|
| Shape | modular, symmetrical, serviceable, calm surfaces | heavy, asymmetrical, savage, but made on purpose |
| Material | painted steel, titanium, ceramic, concrete | hand-forged dark steel, bone, tusk, stone, timber, hide |
| Accent | blue, cyan, white | amber, orange, green |
| Aether | contained in housings, focused | bound into matter, hotter |
| Wrong | excess glow, fragile parts, decoration | random spikes, flimsy huts, medieval costume, primitive look |

Both: no design that is recognizable from another game. Faction colour is an accent, never the whole surface.

## By stage

| Under review | Judge | Leave for later |
|---|---|---|
| References | Same design in all views, clean cut-out, pose, no text; can it be built | Resolution above what the texture needs |
| 3D model candidates | Silhouette, proportions, missing or invented parts. Compare all candidates; pick one | Texture sharpness, triangles |
| Game mesh | What was lost against the source: horns, fingers, thin parts, flat faces | Colour |
| Materials | Everything on the rubric but motion. The main critique | Rig |
| Rig | Test poses: collapsing joints, plates that bend, weapon in the hand | Quality of the clips |
| Animation | Weight, anticipation, clear key pose, feet that do not slide, loop. An attack must be readable at 38 m | Small jitter that 38 m hides |
| Detail levels | Each level at the zoom where it is used, never larger | Its look close up |
| Export | The complete asset in the game | – |

## Measurements

They support the eye and never replace it. The evidence script prints them.

| Number | Meaning | Look closer when |
|---|---|---|
| outline match | overlap of model and reference outline, by side | under 0.85 (a weapon that is missing in the picture lowers it) |
| colour distance | mean difference of the average colour, 0 to 255 | over 25 |
| contrast range | light to dark without the outer 5% | under 90: flat; the reference value stands beside it |
| against the ground | difference in brightness from the ground of the match | under 15: sinks into the ground |

## What generated assets get wrong

Check each of these on purpose:

- smeared or stretched colour on tops, soles, under arms and between legs, where no view showed the surface
- doubled edges or ghosts where two views were joined
- left and right mixed up: emblem, single pauldron, weapon hand
- melted hands, eyes, teeth, straps and buckles; parts fused that should be separate
- emblem redrawn wrong; letters that are not letters
- shadows of the reference picture painted into the colour
- one shine for everything: skin, leather and steel look like plastic
- glow that is white or missing, or a fire that is a solid lump
