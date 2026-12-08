"""coupledharm: certify how the probability of harm between two optimisers depends on the evaluation coupling."""
from .bands import BernsteinBand, Certification, basis, certify_polynomial, cp_bounds, restriction
from .design import acceptance_ceiling, min_node_size, min_stratum_size, plan, stratum_mask
from .grids import lp_grid, node_bounds, protected_grid
from .report import endpoint_report

__all__ = ["BernsteinBand", "Certification", "basis", "certify_polynomial", "cp_bounds", "restriction",
           "acceptance_ceiling", "min_node_size", "min_stratum_size", "plan", "stratum_mask",
           "lp_grid", "node_bounds", "protected_grid", "endpoint_report"]
__version__ = "0.1.0"
