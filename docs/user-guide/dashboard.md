# Dashboard

The dashboard shows the jobs submitted inside the selected date range on the selected cluster, aggregated by the binning period chosen in the sidebar.

## Layout

Every section opens with the same row: its timeline at half the width, so the period axes line up from section to section, then the distribution of its per-period values and its per-job chart at a quarter each. Users has no per-job chart and shows its timeline and activity frequency at half each. Node charts, the allocation gauge, allocation over time and efficiency follow at full width. On narrower screens the row wraps to two columns with the per-job chart below them, and then to one column. Stacked charts show their legend above the plot.

## Binning period

Time-series charts bin jobs by their start time into days, weeks (starting Monday), months or years. `Auto` picks a period from the length of the date range.

## Empty periods

The time axis of every time-series chart covers the whole selected date range, including periods in which no job started. How an empty period is drawn depends on what the chart measures:

- Counts and sums (submitted jobs, active users, CPU, GPU and memory hours, and the stacked duration and waiting-time shares) show zero.
- Averages, percentiles and efficiencies (waiting time and job duration over time and their trend bands, CPU and memory efficiency) have no value in an empty period and leave a gap in the line and in the P25-P75 band, so neither is drawn through periods that were never measured.
- The P25-P75 band of an isolated period, one with empty periods on both sides, is drawn as a vertical bar from P25 to P75 at that period.
- A trend chart with no measured period in the whole range shows an empty axis.

A period whose jobs all lack the measured column, for example CPU efficiency before the agent reported `CPUUsedHours`, is also drawn as a gap.

Histograms of per-period values (jobs per period, hours per period) only use periods in which at least one job started.

## Per-job charts

CPUs, GPUs, nodes and requested memory per job are counted in power-of-two bins: 1, 2, 3–4, 5–8, 9–16 and so on, up to the bin that holds the largest value in the range, with empty bins in between kept so the axis is even. Every job is in exactly one bar, so the bars add up to the number of jobs the chart counts, which its title gives. CPUs and nodes per job count every job, with jobs that were never allocated any in a bar "0"; GPUs per job counts the jobs with at least one GPU; memory per job counts the jobs whose requested memory is known, rounded up to whole GB.

## Hardware changes

Time-series charts mark the days on which the cluster's hardware changed, from the capacity history the configuration sync reads from SLURM accounting. Changes are grouped per day and compared on nodes, CPUs, GPUs and memory; changes of other accounting values, such as billing weights, are not marked. A marker is labelled with the first change, and hovering over the label shows all of them, for example "+17 nodes, CPUs 1,152 → 2,240, GPUs 60 → 111, memory 15,500 → 27,500 GB" (memory as SLURM records it); the first period is marked "Accounting record starts". That is where SLURM's accounting began recording the cluster's capacity, which can be later than the cluster's first jobs: when the accounting database is recreated or the cluster is registered again, jobs uploaded earlier remain in the dashboard while the record starts anew. Only changes inside the selected date range are shown, and charts binned by year have no markers. A cluster without a capacity history has no markers.

## Cluster hardware card

The last card in the row of summary cards shows the cluster's hardware at the end of the selected date range: nodes, CPUs, GPUs and memory (as SLURM records it), from the capacity history period that covers the end of the range's last day. For a range ending today this is the current hardware. Below it the card gives the number of hardware-change markers inside the selected range. A cluster without a capacity history shows the totals of the nodes reported by the last configuration sync, labelled "last sync", and no marker count. A cluster with neither, or a range that ends before its capacity history begins, has no hardware card.

## Names in charts

Account, partition, node, QOS, state and user names come from SLURM through the agent. Charts show them as plain text: markup in a name, such as `<a href="...">` or `<b>`, is displayed literally and never becomes a link or formatting.

## Switching cluster

The Users filter and colour by User are shown to admins only; see [Roles and access](configuration.md#roles-and-access).

Changing the cluster in the sidebar keeps the other selections. The date range is kept and only moved inside the new cluster's data range when it falls outside it. Binning period, colour dimension, account name format and the node chart options are unchanged. Selected partitions, accounts, users, QOS values and states are kept where the new cluster has them; a value the new cluster does not have is dropped, because it could not be seen or unticked in the sidebar.
