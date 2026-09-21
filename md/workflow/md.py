import argparse
import os
import re
import sys
from pathlib import Path

from pycompss.api.api import compss_barrier, compss_snapshot
from pycompss.api.binary import binary
from pycompss.api.constraint import constraint
from pycompss.api.mpi import mpi
from pycompss.api.parameter import (
    FILE_IN,
    FILE_IN_STDIN,
    FILE_INOUT,
    FILE_OUT,
    FILE_OUT_STDOUT,
    IN,
    Type,
)
from pycompss.api.task import task

# =========== ====================== =========== #
# ===========     GLOBAL VARIABLES   =========== #
# =========== ====================== =========== #
# Load environmental variables
COMPSS_HOME = os.environ["COMPSS_HOME"]
GMXBIN_NAME = os.environ["GMXBIN_NAME"]

# Arguments to control OpenMP threads etc.
# NOTE: it can be changed in the Worflow, placed here for convinience
OPENMP_THREADS = os.environ.get("OMP_NUM_THREADS", "1")

# Dynamic selection of MPI executable
CLUSTERNAME = os.environ.get("CLUSTERNAME", "")
if CLUSTERNAME in ("lumi", "dardel"):
  MPI_RUNNER = "srun"
elif CLUSTERNAME in ("leonardo", "mn5"):
  MPI_RUNNER = "mpirun"
else:
  raise ValueError("Did you set CLUSTERNAME?")


# =========== ====================== =========== #
# ===========          TASKS         =========== #
# =========== ====================== =========== #


@binary(
    binary="pdb_delhetatm",  # the bin absolute path is in PATH when venv is active
)
@task(pdb_original=FILE_IN, pdb_protein_only={Type: FILE_OUT_STDOUT})
def remove_heteratom(pdb_original, pdb_protein_only) -> None:
    """pdb_delhetatm < pdb_original > pdb_protein_only
    Remove HETATOM from the PDB

    Note: pdb_delhetatm removes CONECT lines related to HETATM removed
    """
    pass


@binary(
    binary=GMXBIN_NAME,
<<<<<<< HEAD
    args="pdb2gmx -f {{protein}} -o {{structure}} -p {{topology}} -ignh -ff {{ff}} -water {{water}} -ter -merge all < {{select}}",
=======
    args="pdb2gmx -f {{protein}} -o {{structure}} -p {{topology}} -ignh -ff {{ff}} -water {{water}} -merge all < {{select}}",
>>>>>>> 836baef (change in inputs: prepare for modelling outputs to be the MD inputs)
)
@task(
    protein=FILE_IN,
    structure=FILE_OUT,
    topology=FILE_OUT,
    posre=FILE_OUT,
    select=FILE_IN,
)
def generate_topology(
    protein=None,
    structure=None,
    topology=None,
    posre=None,
    ff=None,
    water=None,
    select=None,
) -> None:
    """Generate topology file and posre.itp. the -merge all optino is used to have a single top"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="editconf -f {{structure_processed}} -o {{structure_box}} -c -d 1.0 -bt triclinic",
)
@task(structure_processed=FILE_IN, structure_box=FILE_OUT)
def define_box(structure_processed=None, structure_box=None) -> None:
    """Create structure file with simulation box"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="solvate -cp {{structure_box}} -cs spc216.gro -o {{protein_solvated}} -p {{topology}}",
)
@task(structure_box=FILE_IN, protein_solvated=FILE_OUT, topology=FILE_INOUT)
def solvate(
    structure_box=None,
    protein_solvated=None,
    topology=None,  # note: the top file is modified hence is used as input
) -> None:
    """Introduce generic equilibrate 3-point solvent and modify top file"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="grompp -f {{ions}} -c {{protein_solvated}} -p {{topology}} -o {{ions_tpr}}",
)
@task(
    ions=FILE_IN,
    protein_solvated=FILE_IN,
    topology=FILE_INOUT,
    ions_tpr=FILE_OUT,
)
def ions_preprocess(
    ions=None,
    protein_solvated=None,
    topology=None,
    ions_tpr=None,
) -> None:
    """Preprocess to ions insertion"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="genion -s {{ions_tpr}} -o {{protein_ions}} -conc 0.15 -p {{topology}} -pname NA -nname CL -neutral",
)
@task(
    ions_tpr=FILE_IN,
    protein_ions=FILE_OUT,
    topology=FILE_INOUT,
    ion_type_selection={Type: FILE_IN_STDIN},
)
def ions_substitution(
    ions_tpr=None,
    protein_ions=None,
    topology=None,
    ion_type_selection=None,
) -> None:
    """command < genions.group

    Ions insertion to have a neutrilized system
    """
    pass


@binary(
    binary=GMXBIN_NAME,
    args="grompp -f {{emin_mdp}} -c {{protein_ions}} -p {{topology}} -o {{emin_tpr}}",
)
@task(
    emin_mdp=FILE_IN,
    protein_ions=FILE_IN,
    topology=FILE_INOUT,
    emin_tpr=FILE_OUT,
)
def emin_preprocess(
    emin_mdp=None, protein_ions=None, topology=None, emin_tpr=None
) -> None:
    """Preprocess for energy minimization"""
    pass


# NOTE that computing units here are used to specify
# the number of cores available for the task (< than the available CPUS_PER_NODE).
# In this case, it is use to specify the number of OpenMP threads
# NOTE: on some Gromacs installation, you might need the additional flag "-ntmpi 1" in all mdrun commands
@constraint(computing_units=OPENMP_THREADS)
@binary(
    binary=GMXBIN_NAME,
    args="mdrun -s {{emin_tpr}} -c {{protein_emin}} -ntomp {{omp}} -g {{log}} -e {{energy_file}}",
)
@task(
    emin_tpr=FILE_IN, protein_emin=FILE_OUT, omp=IN, log=FILE_OUT, energy_file=FILE_OUT
)
def enmin(
    emin_tpr=None,
    protein_emin=None,
    omp=OPENMP_THREADS,
    log=None,
    energy_file=None,
) -> None:
    """Energy minimization"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="grompp -f {{nvt_mdp}} -c {{protein_eq}} -r {{protein_eq}} -p {{topology}} -o {{nvt_tpr}}",
)
@task(
    nvt_mdp=FILE_IN,
    protein_eq=FILE_IN,
    posre=FILE_IN,
    topology=FILE_INOUT,
    nvt_tpr=FILE_OUT,
)
def nvt_preprocess(
    nvt_mdp=None, protein_eq=None, posre=None, topology=None, nvt_tpr=None
) -> None:
    """Preprocess for NVT equilibratrion simulation"""
    pass


@constraint(
    processors=[
        {"processorType": "CPU", "computingUnits": OPENMP_THREADS},
        {"processorType": "GPU", "computingUnits": "1"},
    ]
)
@mpi(
    runner=MPI_RUNNER,
    binary=GMXBIN_NAME,
    processes_per_node=1,
    args="mdrun -s {{nvt_tpr}} -ntomp {{omp}} -pin on -nb gpu -pme gpu -pmefft gpu -bonded gpu -update gpu -g {{log}} -c {{protein_nvt}} -cpo {{nvt_cpt}} -e {{nvt_energy}}",
)
@task(
    nvt_tpr=FILE_IN,
    omp=IN,
    log=FILE_OUT,
    protein_nvt=FILE_OUT,
    nvt_cpt=FILE_OUT,
    nvt_energy=FILE_OUT,
)
def eq_nvt(
    nvt_tpr=None,
    omp=OPENMP_THREADS,
    log=None,
    protein_nvt=None,
    nvt_cpt=None,
    nvt_energy=None,
) -> None:
    """Perform the equilibration NVT simulation"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="grompp -f {{npt_mdp}} -c {{protein_eq}} -r {{protein_eq}} -p {{topology}} -o {{npt_tpr}}",
)
@task(
    npt_mdp=FILE_IN,
    protein_eq=FILE_IN,
    posre=FILE_IN,
    topology=FILE_INOUT,
    npt_tpr=FILE_OUT,
)
def npt_preprocess(
    npt_mdp=None,
    protein_eq=None,
    posre=None,
    topology=None,
    npt_tpr=None,
) -> None:
    """Preprocess for NPT equilibratrion simulation"""
    pass


@constraint(
    processors=[
        {"processorType": "CPU", "computingUnits": OPENMP_THREADS},
        {"processorType": "GPU", "computingUnits": "1"},
    ]
)
@mpi(
    runner=MPI_RUNNER,
    binary="gpu_wrap.sh",
    processes_per_node=1,
    args=GMXBIN_NAME + " mdrun -s {{npt_tpr}} -ntomp {{omp}} -pin on -nb gpu -pme gpu -pmefft gpu -bonded gpu -update gpu -g {{log}} -c {{protein_npt}} -cpo {{npt_cpt}} -e {{npt_energy}} -x {{npt_traj}}",
)
@task(
    npt_tpr=FILE_IN,
    omp=IN,
    log=FILE_OUT,
    protein_npt=FILE_OUT,
    npt_cpt=FILE_OUT,
    npt_energy=FILE_OUT,
    npt_traj=FILE_OUT,
)
def npt(
    npt_tpr=None,
    omp=OPENMP_THREADS,
    log=None,
    protein_npt=None,
    npt_cpt=None,
    npt_energy=None,
    npt_traj=None,
) -> None:
    """Perform the NPT simulation"""
    pass


@binary(
    binary=GMXBIN_NAME,
    args="energy -f {{edr_file}}",
)
@task(
    quantity={Type: FILE_IN_STDIN},
    edr_file=FILE_IN,
    std_out=FILE_OUT_STDOUT,
)
def gmx_energy(quantity=None, edr_file=None, std_out=None):
    """Run gmx energy < quantity"""


@task(
    gmx_energy_output=FILE_IN,
    mdp=FILE_IN,
    quantity=IN,
    returns=bool,
)
def check_equilibration(gmx_energy_output=None, mdp=None, quantity=None) -> bool:
    """
    Check if equilibration is reached. Returns False if not, True otherwise.

    If quantity == Pressure, density is also checked to be >1000 and <1100
    """

    def parse_mdp(path, required_keys):
        """Parse values used by the user. Raises ValueError if required keys missing."""
        vals = {}
        with open(path) as f:
            for line in f:
                line = line.split(";")[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    vals[k.strip()] = v.strip()
        for key in required_keys:
            if key not in vals:
                raise ValueError(f"Required parameter '{key}' not found in {path}")
        return vals

    def get_energy_stats(stream, term_name):
        # Parse statistics output
        # GROMACS energy output format:
        # Energy                      Average   Err.Est.       RMSD  Tot-Drift
        # -------------------------------------------------------------------------------
        # Pressure                   -44.0889         41    172.325     220.86  (bar)
        with open(stream, "r") as result:
            for line in result:
                line_stripped = line.strip()
                # Match line starting with term_name (case-insensitive, flexible whitespace)
                if line_stripped.lower().startswith(term_name.lower()):
                    # Extract all floating-point numbers from the line (handles negative, scientific notation)
                    numbers = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", line_stripped)
                    if len(numbers) >= 4:
                        avg, err, rmsd, drift = map(float, numbers[:4])
                        return avg, err, rmsd, drift
        return None, None, None, None

    if quantity == "Temperature":
        params = parse_mdp(mdp, ["ref_t"])
        ref_t = float(params["ref_t"])
        temp_avg, temp_err, _, _ = get_energy_stats(gmx_energy_output, "Temperature")
        temp_ok = abs(temp_avg - ref_t) <= 2 * temp_err
    elif quantity == "Pressure":
        params = parse_mdp(mdp, ["ref_p"])
        ref_p = float(params["ref_p"])
        press_avg, press_err, _, _ = get_energy_stats(gmx_energy_output, "Pressure")
        press_ok = abs(press_avg - ref_p) <= 2 * press_err
        dens_avg, _, _, _ = get_energy_stats(gmx_energy_output, "Density")
        dens_ok = 1000 < dens_avg < 1100
    else:
        raise ValueError("you need to specify a Quantity that can be extracted with gmx energy from the edr file")


    if quantity == "Temperature":
        check = temp_ok
        str_err = f"T={temp_avg:.2f}±{temp_err:.2f} (ref={ref_t})"
    elif quantity == "Pressure":
        check = (press_ok and dens_ok)
        str_err = f"P={press_avg:.2f}±{press_err:.2f} (ref={ref_p}), Density={dens_avg:.2f}"

    if not check:
        print(
            f"WARNING: Equilibration not reached:"
            f"{str_err}",
            file=sys.stderr,
        )
        return False
    return True


# =========== ====================== =========== #
# =========== WORKFLOW SPECIFICATION =========== #
# =========== ====================== =========== #
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset",
        "-d",
        type=str,
        required=True,
        help="Dataset absolute path with PDBs and Gromacs mdm files",
    )
    parser.add_argument(
        "--output", "-o", type=str, required=True, help="Output absolute path"
    )
    args = parser.parse_args()

    dataset = args.dataset
    output_dir = args.output

    # Checks
    dataset = Path(dataset).absolute().resolve()
    if not dataset.exists():
        raise FileNotFoundError(f"Dataset {str(dataset)} does not exist.")
    output_dir = Path(output_dir).absolute().resolve()
    if not output_dir.exists():
        output_dir.mkdir(parents=True, exist_ok=True)

    input_dirs = [d for d in dataset.iterdir() if d.is_dir()]
    print(f"Input directories found:\n{input_dirs}")

    out = {}

    for input_dir in input_dirs:
        # create sub-directory for each protein
        output_subdir = output_dir / input_dir.name
        output_subdir.mkdir(parents=True, exist_ok=True)

        # Find PDB file in the input directory
        pdb_files = list(input_dir.glob("*.pdb"))
        if not pdb_files:
            print(f"Warning: No PDB file found in {input_dir}, skipping.")
            continue
        pdb = pdb_files[0]

        # +++++++++++ Cleaning input structures
        pdb_protein_only = str(output_subdir / "protein_only.pdb")
        remove_heteratom(str(pdb), pdb_protein_only)

        # +++++++++++ Generate Topology files
        ff = "charmm36-jul2022"
        topology = str(output_subdir / "topology.top")
        posre = str(output_subdir / "posre.itp")
        structure_processed = str(output_subdir / "structure_processed.gro")
        select_file = str(input_dir / "select.txt")
        generate_topology(
            protein=pdb_protein_only,
            topology=topology,
            posre=posre,
            structure=structure_processed,
            ff=ff,
            water="tip3p",
            select=select_file,
        )

        # +++++++++++ Solvation
        structure_box = str(output_subdir / "structure_box.gro")
        define_box(structure_processed=structure_processed, structure_box=structure_box)

        protein_solvated = str(output_subdir / "protein_solvated.gro")
        solvate(
            structure_box=structure_box,
            protein_solvated=protein_solvated,
            topology=topology,
        )

        # +++++++++++ Add Ions
        # Prepocess:
        # Here we just need the binary tpr file to forward to genions
        # Create an empty mdp file for the ions, no settings are required
        ions_mdp = output_subdir / "ions.mdp"
        ions_mdp.touch()
        ions_tpr = str(output_subdir / "ions.tpr")
        ions_preprocess(
            ions=str(ions_mdp),
            protein_solvated=protein_solvated,
            topology=topology,
            ions_tpr=ions_tpr,
        )
        group_file = output_subdir / "genions.group"
        with open(group_file, "w") as gf:
            gf.write("SOL\n")
        protein_neutralized = str(output_subdir / "protein_ions.gro")
        ions_substitution(
            ions_tpr=ions_tpr,
            protein_ions=protein_neutralized,
            topology=topology,
            ion_type_selection=str(group_file),
        )

        # +++++++++++ Energy Minimization
        emin_mdp = str(input_dir / "emin-charmm.mdp")
        emin_tpr = str(output_subdir / "em.tpr")
        emin_preprocess(
            emin_mdp=emin_mdp,
            protein_ions=protein_neutralized,
            topology=topology,
            emin_tpr=emin_tpr,
        )
        protein_emin = str(output_subdir / "protein_emin.gro")
        emin_log = str(output_subdir / "emin_log.log")
        emin_file = str(output_subdir / "emin.edr")
        enmin(
            emin_tpr=emin_tpr,
            protein_emin=protein_emin,
            log=emin_log,
            energy_file=emin_file,
        )

        # +++++++++++ Equilibration run
        # NVT
        nvt_mdp = str(input_dir / "nvt-charmm.mdp")
        nvt_tpr = str(output_subdir / "nvt.tpr")
        nvt_preprocess(
            nvt_mdp=nvt_mdp,
            protein_eq=protein_emin,
            topology=topology,
            posre=posre,
            nvt_tpr=nvt_tpr,
        )

        nvt_log = str(output_subdir / "nvt_log.log")
        protein_nvt = str(output_subdir / "protein_nvt.gro")
        nvt_cpt = str(output_subdir / "nvt_traj.cpt")
        nvt_energy = str(output_subdir / "nvt_energy.edr")
        eq_nvt(
            nvt_tpr=nvt_tpr,
            log=nvt_log,
            protein_nvt=protein_nvt,
            nvt_cpt=nvt_cpt,
            nvt_energy=nvt_energy,
        )

        # NPT
        npt_mdp = str(input_dir / "npt-charmm.mdp")
        npt_tpr = str(output_subdir / "npt.tpr")
        npt_preprocess(
            npt_mdp=npt_mdp,
            protein_eq=protein_nvt,
            posre=posre,
            topology=topology,
            npt_tpr=npt_tpr,
        )

        npt_log = str(output_subdir / "npt_log.log")
        protein_npt = str(output_subdir / "protein_npt.gro")
        npt_cpt = str(output_subdir / "npt_traj.cpt")
        npt_energy = str(output_subdir / "npt_energy.edr")
        npt(
            npt_tpr=npt_tpr,
            log=npt_log,
            protein_npt=protein_npt,
            npt_cpt=npt_cpt,
            npt_energy=npt_energy,
        )

        eq_temp = str(output_subdir / "eq_temp.txt")
        q_temp = "Temperature"
        quantity_t_file = output_subdir / "quantity_temperature.txt"
        with open(quantity_t_file, "w") as gf:
            gf.write(q_temp + "\n")
        gmx_energy(quantity=str(quantity_t_file), edr_file=npt_energy, std_out=eq_temp)
        temp_check = check_equilibration(gmx_energy_output=eq_temp, mdp=nvt_mdp, quantity=q_temp)

        eq_p_rho = str(output_subdir / "eq_p_rho.txt")
        q_p_rho = "Pressure\nDensity"
        quantity_pr_file = output_subdir / "quantity_p_rho.txt"
        with open(quantity_pr_file, "w") as gf:
            gf.write(q_p_rho + "\n")
        gmx_energy(quantity=str(quantity_pr_file), edr_file=npt_energy, std_out=eq_p_rho)
        p_rho_check = check_equilibration(gmx_energy_output=eq_p_rho, mdp=npt_mdp, quantity="Pressure")

        compss_barrier()  # barrier to wait for equilibration to be checked

        if not (temp_check and p_rho_check):
            print(f"Skipping production run for {pdb.stem}.", file=sys.stderr)
            continue

        # save out variables
        out[pdb.stem] = [topology, protein_npt]

        # +++++++++++ Production run
        # Note: same structure and functions as eq
        prod_npt_mdp = str(input_dir / "md-charmm.mdp")
        prod_npt_tpr = str(output_subdir / "prod_npt.tpr")
        npt_preprocess(
            npt_mdp=prod_npt_mdp,
            protein_eq=protein_npt,
            topology=topology,
            npt_tpr=prod_npt_tpr,
        )

        prod_npt_log = str(output_subdir / "prod_npt_log.log")
        protein_prod_npt = str(output_subdir / "protein_prod_npt.gro")
        prod_npt_cpt = str(output_subdir / "prod_npt_traj.cpt")
        prod_npt_energy = str(output_subdir / "prod_npt_energy.edr")
        prod_npt_traj = str(output_subdir / "traj.xtc")
        npt(
            npt_tpr=prod_npt_tpr,
            log=prod_npt_log,
            protein_npt=protein_prod_npt,
            npt_cpt=prod_npt_cpt,
            npt_energy=prod_npt_energy,
            npt_traj=prod_npt_traj,
        )

        prod_npt_log2 = str(output_subdir / "prod_npt_log2.log")
        protein_prod_npt2 = str(output_subdir / "protein_prod_npt2.gro")
        prod_npt_cpt2 = str(output_subdir / "prod_npt_traj2.cpt")
        prod_npt_energy2 = str(output_subdir / "prod_npt_energy2.edr")
        prod_npt_traj2 = str(output_subdir / "traj2.xtc")
        npt(
            npt_tpr=prod_npt_tpr,
            log=prod_npt_log2,
            protein_npt=protein_prod_npt2,
            npt_cpt=prod_npt_cpt2,
            npt_energy=prod_npt_energy2,
            npt_traj=prod_npt_traj2,
        )

        prod_npt_log3 = str(output_subdir / "prod_npt_log3.log")
        protein_prod_npt3 = str(output_subdir / "protein_prod_npt3.gro")
        prod_npt_cpt3 = str(output_subdir / "prod_npt_traj3.cpt")
        prod_npt_energy3 = str(output_subdir / "prod_npt_energy3.edr")
        prod_npt_traj3 = str(output_subdir / "traj3.xtc")
        npt(
            npt_tpr=prod_npt_tpr,
            log=prod_npt_log3,
            protein_npt=protein_prod_npt3,
            npt_cpt=prod_npt_cpt3,
            npt_energy=prod_npt_energy3,
            npt_traj=prod_npt_traj3,
        )

        prod_npt_log4 = str(output_subdir / "prod_npt_log4.log")
        protein_prod_npt4 = str(output_subdir / "protein_prod_npt4.gro")
        prod_npt_cpt4 = str(output_subdir / "prod_npt_traj4.cpt")
        prod_npt_energy4 = str(output_subdir / "prod_npt_energy4.edr")
        prod_npt_traj4 = str(output_subdir / "traj4.xtc")
        npt(
            npt_tpr=prod_npt_tpr,
            log=prod_npt_log4,
            protein_npt=protein_prod_npt4,
            npt_cpt=prod_npt_cpt4,
            npt_energy=prod_npt_energy4,
            npt_traj=prod_npt_traj4,
        )

    # compss_barrier()
    # compss_snapshot()

    # for pdb in pdb_files:
    #     output_subdir = output_dir / pdb.stem

    #     topology = out[pdb.stem][0]
    #     protein_npt = out[pdb.stem][1]

    #     # +++++++++++ Production run
    #     # Note: same structure and functions as eq
    #     prod_npt_mdp = str(dataset / "md-charmm.mdp")
    #     prod_npt_tpr = str(output_subdir / "prod_npt.tpr")
    #     npt_preprocess(
    #         npt_mdp=prod_npt_mdp,
    #         protein_eq=protein_npt,
    #         topology=topology,
    #         npt_tpr=prod_npt_tpr,
    #     )

    #     prod_npt_log = str(output_subdir / "prod_npt_log.log")
    #     protein_prod_npt = str(output_subdir / "protein_prod_npt.gro")
    #     prod_npt_cpt = str(output_subdir / "prod_npt_traj.cpt")
    #     prod_npt_energy = str(output_subdir / "prod_npt_energy.edr")
    #     npt(
    #         npt_tpr=prod_npt_tpr,
    #         log=prod_npt_log,
    #         protein_npt=protein_prod_npt,
    #         npt_cpt=prod_npt_cpt,
    #         npt_energy=prod_npt_energy,
    #     )


if __name__ == "__main__":
    main()
