"""Public API for run-hy8, a package to interact with the HY-8 hydraulics program."""

from ._flow_range import validate_flow_range_precision
from .classes_references import UnitSystem
from .config import load_project_from_json, project_from_mapping
from .ellipse_catalogue import (
    CONCRETE_ELLIPSE_CATALOGUE,
    ELLIPSE_CATALOGUE_MATCH_TOLERANCE_M,
    STEEL_OR_ALUMINUM_ELLIPSE_CATALOGUE,
    EllipticalCatalogueSize,
    find_concrete_ellipse_catalogue_size,
    find_ellipse_catalogue_size,
    find_steel_or_aluminum_ellipse_catalogue_size,
)
from .executor import Hy8Executable
from .hy8_path import read_hy8_path_file, resolve_hy8_path, save_hy8_path
from .hydraulics import HydraulicsResult
from .inlet_configurations import (
    CircularConcreteInlet,
    CircularCorrugatedSteelInlet,
    CircularHdpeInlet,
    ConcreteBoxInlet,
    EllipticalConcreteInlet,
    EllipticalSteelOrAluminumInlet,
    SupportedInletConfiguration,
)
from .models import (
    CulvertBarrel,
    CulvertCrossing,
    FlowDefinition,
    Hy8Project,
    LegacyInletConfigurationWarning,
    RoadwayProfile,
    TailwaterDefinition,
)
from .overtopping import RoadwayOvertoppingError, RoadwayOvertoppingWarning, check_roadway_overtopping
from .reader import culvert_dataframe, load_project_from_hy8
from .results import (
    Hy8CulvertResult,
    Hy8ResultRow,
    Hy8Results,
    ParsedReport,
    ReportUnitEvidence,
    parse_rsql,
    parse_rsql_with_units,
    parse_rst,
    parse_rst_with_units,
)
from .type_helpers import (
    CulvertMaterial,
    CulvertShape,
    FlowMethod,
    ImprovedInletEdgeType,
    InletEdgeType,
    InletEdgeType71,
    InletType,
    RoadwayOvertoppingPolicy,
    RoadwayShape,
    RoadwaySurface,
    TailwaterType,
)
from .unit_contracts import field_units
from .writer import Hy8FileWriter

__all__: list[str] = [
    "CONCRETE_ELLIPSE_CATALOGUE",
    "ELLIPSE_CATALOGUE_MATCH_TOLERANCE_M",
    "STEEL_OR_ALUMINUM_ELLIPSE_CATALOGUE",
    "CircularConcreteInlet",
    "CircularCorrugatedSteelInlet",
    "CircularHdpeInlet",
    "ConcreteBoxInlet",
    "CulvertBarrel",
    "CulvertCrossing",
    "CulvertMaterial",
    "CulvertShape",
    "EllipticalCatalogueSize",
    "EllipticalConcreteInlet",
    "EllipticalSteelOrAluminumInlet",
    "FlowDefinition",
    "FlowMethod",
    "Hy8CulvertResult",
    "Hy8Executable",
    "Hy8FileWriter",
    "Hy8Project",
    "Hy8ResultRow",
    "Hy8Results",
    "HydraulicsResult",
    "ImprovedInletEdgeType",
    "InletEdgeType",
    "InletEdgeType71",
    "InletType",
    "LegacyInletConfigurationWarning",
    "ParsedReport",
    "ReportUnitEvidence",
    "RoadwayOvertoppingError",
    "RoadwayOvertoppingPolicy",
    "RoadwayOvertoppingWarning",
    "RoadwayProfile",
    "RoadwayShape",
    "RoadwaySurface",
    "SupportedInletConfiguration",
    "TailwaterDefinition",
    "TailwaterType",
    "UnitSystem",
    "check_roadway_overtopping",
    "culvert_dataframe",
    "field_units",
    "find_concrete_ellipse_catalogue_size",
    "find_ellipse_catalogue_size",
    "find_steel_or_aluminum_ellipse_catalogue_size",
    "load_project_from_hy8",
    "load_project_from_json",
    "parse_rsql",
    "parse_rsql_with_units",
    "parse_rst",
    "parse_rst_with_units",
    "project_from_mapping",
    "read_hy8_path_file",
    "resolve_hy8_path",
    "save_hy8_path",
    "validate_flow_range_precision",
]
