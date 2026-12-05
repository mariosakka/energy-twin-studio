"""ML slice: datasets, grouped splits, temperature/PV surrogates, evaluation (A3)."""
from .dataset import Dataset, load_dataset, write_dataset
from .evaluate import action_sweep, evaluate, evaluate_pv, metrics
from .models import LoadedModel, feature_importance, fit, load_model, save_model
from .pv import fit_pv
from .splits import SplitManifest, make_split, split_frame
from .stub import synthetic_stub_dataset

__all__ = ["Dataset", "LoadedModel", "SplitManifest", "action_sweep", "evaluate", "evaluate_pv",
           "feature_importance", "fit", "fit_pv", "load_dataset", "load_model", "make_split",
           "metrics", "save_model", "split_frame", "synthetic_stub_dataset", "write_dataset"]
