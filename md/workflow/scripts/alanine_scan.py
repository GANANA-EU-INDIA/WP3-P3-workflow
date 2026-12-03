"""This script implements utilities for the alanine scan.

Locate a peptide's residues in a GROMACS GRO file by exact sequence match.
The GRO file is authoritative for residue order.
All returned residue/atom indices are 1-based, matching the GRO file.
For Python slicing: ``u.atoms[atom_start - 1:atom_end]``.

The second part, writes the PMX file for the Alanine mutations.
"""

from __future__ import annotations

import warnings
from difflib import SequenceMatcher
from pathlib import Path

import MDAnalysis as mda
from MDAnalysis.lib.util import convert_aa_code, inverse_aa_codes

# Standard amino acids, including common MD protonation/terminal variants.
# Derived from MDAnalysis so every accepted name is guaranteed to convert;
# CYX/HIP/HSP are common force-field names that MDAnalysis omits.
AA3TO1 = dict(inverse_aa_codes)
AA3TO1.update({"CYX": "C", "HIP": "H", "HSP": "H"})
STANDARD_AA = set(AA3TO1)
CAPS = {"ACE", "NME", "NH2", "NHE", "NMA"}
# GLY and PRO are skipped for the same reason ALA is: these substitutions are
# not comparable to a normal Ala scan.
# - A normal Ala scan truncates a side chain at the beta-carbon, which probes
#   that side chain's contacts.
# - GLY -> ALA adds a methyl and changes backbone conformational freedom.
# - PRO -> ALA removes the ring and the phi restriction, and can change the
#   cis/trans preference of the preceding bond.
# Those effects are largely about backbone conformation, not side-chain
# contacts. gmx_MMPBSA does not support PRO or GLY -> ALA for this reason; its
# developers note that PRO and GLY are special residues that often maintain
# structure.
EXCLUDED = {"A", "G", "P"}


def _sequence(residues) -> str:
    return "".join(AA3TO1[r.resname] for r in residues)


def _pdb_chains(universe) -> dict[str, list]:
    """Return {chain_id: residues} for PDB segments containing protein."""
    chains = {}
    for seg in universe.segments:
        residues = list(seg.residues)
        if any(r.resname in STANDARD_AA for r in residues):
            chains[seg.segid] = residues
    if not chains:
        raise ValueError("No protein residues found in the PDB file.")
    return chains


def _closest_window(sequence: str, peptide: str) -> str:
    if len(sequence) < len(peptide):
        return sequence
    best_pos = max(
        range(len(sequence) - len(peptide) + 1),
        key=lambda i: SequenceMatcher(
            None, sequence[i : i + len(peptide)], peptide
        ).ratio(),
    )
    return sequence[best_pos : best_pos + len(peptide)]


def _match_positions(sequence: str, peptide: str) -> list[int]:
    positions = []
    start = 0
    while True:
        pos = sequence.find(peptide, start)
        if pos == -1:
            return positions
        positions.append(pos)
        start = pos + 1


def find_peptide_residues(
    pdb_path: str,
    gro_path: str,
    peptide_chain: str | None = None,
) -> dict:
    """Find a peptide in the GRO residue order by exact sequence match.

    Parameters
    ----------
    pdb_path:
        PDB file containing the complex.
    gro_path:
        GROMACS .gro file; authoritative for residue order and numbering.
    peptide_chain:
        PDB chain ID of the peptide (e.g. ``"P"``).  If omitted, the shortest
        protein chain is used.

    Returns
    -------
    dict with 1-based ``res_start``/``res_stop`` (global order in the GRO file),
    ``resids`` (numbers as written in the GRO file), and 1-based
    ``atom_start``/``atom_end``.

    Raises
    ------
    ValueError
        If the peptide is not found exactly once.
    """
    pdb = mda.Universe(str(pdb_path))
    chains = _pdb_chains(pdb)

    if peptide_chain is None:
        peptide_chain = min(
            chains,
            key=lambda cid: sum(r.resname in STANDARD_AA for r in chains[cid]),
        )
        warnings.warn(
            f"No peptide_chain given; using shortest chain {peptide_chain!r}.",
            stacklevel=2,
        )
    elif peptide_chain not in chains:
        raise ValueError(
            f"Chain {peptide_chain!r} not found in PDB. "
            f"Available chains: {sorted(chains)}"
        )

    chain_residues = chains[peptide_chain]
    unsupported = [r for r in chain_residues if r.resname not in STANDARD_AA | CAPS]
    if unsupported:
        bad = ", ".join(f"{r.resname}{r.resid}" for r in unsupported)
        raise ValueError(
            f"Unsupported residue(s) in peptide chain {peptide_chain!r}: {bad}. "
            "Add an alias to AA3TO1 or CAPS."
        )

    peptide_sequence = _sequence([r for r in chain_residues if r.resname not in CAPS])
    if not peptide_sequence:
        raise ValueError("Peptide sequence is empty.")

    gro = mda.Universe(str(gro_path))
    protein = [r for r in gro.residues if r.resname in STANDARD_AA]
    if not protein:
        raise ValueError("No protein residues found in the GRO file.")
    gro_sequence = _sequence(protein)

    positions = _match_positions(gro_sequence, peptide_sequence)
    if not positions:
        raise ValueError(
            f"Peptide {peptide_sequence!r} not found in the GRO protein sequence. "
            f"Closest window: {_closest_window(gro_sequence, peptide_sequence)!r}"
        )
    if len(positions) > 1:
        candidates = []
        for pos in positions:
            matched = protein[pos : pos + len(peptide_sequence)]
            candidates.append(
                f"global {matched[0].resindex + 1}-{matched[-1].resindex + 1} "
                f"(resids {matched[0].resid}-{matched[-1].resid})"
            )
        raise ValueError(
            f"Peptide {peptide_sequence!r} matches {len(positions)} times; "
            f"refusing to guess: {'; '.join(candidates)}"
        )

    pos = positions[0]
    matched = protein[pos : pos + len(peptide_sequence)]
    span = int(matched[-1].resindex) - int(matched[0].resindex) + 1
    if span != len(matched):
        raise ValueError(
            f"Matched peptide spans {span} GRO residues but only "
            f"{len(matched)} are recognized amino acids; unsupported or "
            "missing residue(s) inside the peptide region."
        )
    return {
        "pdb_chain": peptide_chain,
        "peptide_sequence": peptide_sequence,
        "res_start": int(matched[0].resindex) + 1,
        "res_stop": int(matched[-1].resindex) + 1,
        "resids": [int(r.resid) for r in matched],
        "atom_start": int(matched[0].atoms.indices[0]) + 1,
        "atom_end": int(matched[-1].atoms.indices[-1]) + 1,
        "n_matches": 1,
    }


def alanine_scan_targets(
    lookup: dict,
    trim_n: int = 0,
    trim_c: int = 0,
) -> list[dict]:
    """Select the peptide residues to mutate to alanine.

    Residues already alanine are skipped, as are glycine and proline (see the
    module-level note for why).  ``trim_n`` and ``trim_c`` exclude anchor
    residues at the peptide termini from the scan.

    Parameters
    ----------
    lookup:
        Output of :func:`find_peptide_residues`.
    trim_n:
        Number of residues excluded at the N-terminus of the peptide.
    trim_c:
        Number of residues excluded at the C-terminus of the peptide.

    Returns
    -------
    list of dict
        One entry per mutable residue, with 1-based ``peptide_pos``,
        ``resid`` (number written in the GRO file), ``global_index`` (position
        in the GRO residue order), ``resname``, ``one_letter``, and
        ``mutation`` (e.g. ``"L2A"``).

    Raises
    ------
    ValueError
        If a trim value is negative, or the trims leave no residue.
    """
    if trim_n < 0 or trim_c < 0:
        raise ValueError("trim_n and trim_c must be non-negative.")

    sequence = lookup["peptide_sequence"]
    resids = lookup["resids"]
    n_residues = len(sequence)
    if trim_n + trim_c >= n_residues:
        raise ValueError(
            f"trim_n + trim_c ({trim_n + trim_c}) leaves no residue "
            f"out of {n_residues}."
        )

    targets = []
    for peptide_pos, (one_letter, resid) in enumerate(zip(sequence, resids), start=1):
        if peptide_pos <= trim_n or peptide_pos > n_residues - trim_c:
            continue
        if one_letter in EXCLUDED:
            continue
        targets.append(
            {
                "peptide_pos": peptide_pos,
                "resid": int(resid),
                "global_index": lookup["res_start"] + peptide_pos - 1,
                "resname": convert_aa_code(one_letter),
                "one_letter": one_letter,
                "mutation": f"{one_letter}{peptide_pos}A",
            }
        )
    return targets


def write_mutation_files(targets: list[dict], out_dir: str = ".") -> list[Path]:
    """Write one mutation-list file per alanine-scan target.

    Each file is named ``mutation_list_peptide_{resname}{global_index}A.txt``
    and contains one line, ``{resid} ALA``.

    Parameters
    ----------
    targets:
        Output of :func:`alanine_scan_targets`.
    out_dir:
        Directory to write the files into.  Created if it does not exist.

    Returns
    -------
    list of pathlib.Path
        Paths of the files written, in target order.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for target in targets:
        path = out / (
            f"mutation_list_peptide_{target['resname']}{target['global_index']}A.txt"
        )
        path.write_text(f"{target['resid']} ALA\n")
        paths.append(path)
    return paths
