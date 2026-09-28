# Predictions of pMHC-TCR complexes from the modelling pipeline

- model1 = top ranked model in CAPRI 2026 context

Chains are M = MHC, N = β2-microglobulin, P = peptide, A = TCRα, B = TCRβ in both. Moreover, both are heavy atoms only.

> [!WARNING]
> See `REMARKS` entries in the `pdb` files for more info

How to mutate: `pmx mutate` assign a number **starting from 1** to all residue in the `gro` file. Hence, to select the correct residue of the peptide one needs to compute its id in the residue list. Note: no chain info is stored in the `gro` file.