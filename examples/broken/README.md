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

| Beans | On the table | Found | Setting |
|---|---|---|---|
| normal | 90 | 84 | `SMALLEST_BEAN_IN_PIXELS=120` |
| small | 90 | 93 | `SMALLEST_BEAN_IN_PIXELS=80` |

![Beans found, for eight sizes of the smallest bean](docs/chart.png)
