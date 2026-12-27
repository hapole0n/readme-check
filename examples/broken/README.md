# Bean counter

Counts coffee beans in a photo. On a table with 90 beans it found **87**.
Read how to [set it up](docs/setpu.md) or go to the [results](#result).

![Coffee beans on a wooden table](docs/Beans.jpg)

### How it works

<p align="center">
**Every bean gets a number.**
</p>

<img src="docs/found.jpg">

![The beans get their circles one after another](docs/counting.webp)

## Results

| Setting | On the table | Found | Command |
|---|---|---|---|
| normal | 90 | 84 | `bean-counter --smallest=120` |
| small beans | 90 | 93 | `bean-counter --smallest=80` |

![Beans found, for eight sizes of the smallest bean](docs/chart.png)
