# Contribution Snake Lab

Choose an algorithm below. These are separate animated previews; GitHub READMEs do not run interactive JavaScript.

Calendar: **88 active days** · generated 2027-01-02 (UTC).

| Strategy | Moves | Turns |
| :--- | ---: | ---: |
| [Adaptive](#adaptive) (Optimized) | 181 | 81 |
| [Nearest First](#nearest-first) | 195 | 79 |
| [Optimized](#optimized) | 181 | 81 |
| [Sweep](#sweep) | 197 | 86 |
| [Daily Rotation](#daily-rotation) (Nearest First) | 195 | 79 |

Moves count orthogonal steps from the same border spawn near the first active week, so the snake skips long empty months. A contribution is eaten once per active day, not once per commit.

## Adaptive

Compares complete collision-safe routes, minimizing actual grid moves and then turns. Equal scores use a rotating daily tie-break.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/github-contribution-grid-snake-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/github-contribution-grid-snake.svg">
  <img alt="Adaptive snake" src="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/github-contribution-grid-snake.svg" width="100%">
</picture>

## Nearest First

Breadth-first search over head and tail position finds the nearest reachable contribution on every step.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-nearest-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-nearest.svg">
  <img alt="Nearest First snake" src="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-nearest.svg" width="100%">
</picture>

## Optimized

Tests Manhattan waypoint orders improved by 2-opt, plus Held–Karp exact waypoint ordering on sparse calendars (up to 11 active days). Falls back to the greedy route if it scores better. This is not a proof of global optimality for a moving snake.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-optimized-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-optimized.svg">
  <img alt="Optimized snake" src="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-optimized.svg" width="100%">
</picture>

## Sweep

Visits contribution days column by column in a serpentine order, skipping any cells already eaten en route.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-sweep-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-sweep.svg">
  <img alt="Sweep snake" src="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-sweep.svg" width="100%">
</picture>

## Daily Rotation

Alternates daily between Nearest First, Optimized and Sweep, independently of which route wins.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-rotation-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-rotation.svg">
  <img alt="Daily Rotation snake" src="https://raw.githubusercontent.com/Anish-Sethi-12122/Anish-Sethi-12122/contribution-snake/snake-rotation.svg" width="100%">
</picture>

[Read the Python routing engine](https://github.com/Anish-Sethi-12122/Anish-Sethi-12122/blob/main/scripts/contribution_snake.py)
