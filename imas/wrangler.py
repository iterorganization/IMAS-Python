from typing import Dict, List, Tuple, Union
import numpy as np
from . import IDSFactory
from .ids_convert import convert_ids
from .dd_zip import parse_dd_version
from .ids_toplevel import IDSToplevel
from .backends.netcdf.ids_tensorizer import IDSTensorizer

try:
    import awkward as ak
except ImportError:
    ak = None


def _recursively_put(location, value, ids):
    """
    Traverses the hierarchy of an `ids` object and deposits `value` at
    `location`. A `value` of None (an AoS element without a value, as unwrangle
    returns it) or an empty list for an array of structures leaves the IDS as is.
    """
    if value is None:
        return ids
    # time_slice.profiles_1d.psi
    if "." in location:
        position, sub_location = location.split(".", 1)
        sub_ids = getattr(ids, position)
        if hasattr(sub_ids, "size"):
            N = len(value)
            if N == 0:
                # No values here, other flat entries may still fill this AoS
                return ids
            if sub_ids.size == 0:
                sub_ids.resize(N)
            elif sub_ids.size != N:
                raise ValueError(
                    f"Inconsistent size across flat entries {location}, "
                    f"{N} (flat) vs. ids {sub_ids.size}!"
                )
            # Need to iterate over indices (e.g. equilibrium.time_slice[:].)
            for index in range(N):
                _recursively_put(sub_location, value[index], sub_ids[index])
        else:
            # Need to set an attribute
            # Now get the new substring, e.g. time_slice
            position, sub_location = location.split(".", 1)
            _recursively_put(sub_location, value, sub_ids)
    else:
        setattr(ids, location, value)
    return ids


def wrangle(flat: Dict, source_version: str) -> Dict[str, IDSToplevel]:
    """Build IDSs from a flat dictionary of arrays.

    See :ref:`Flat arrays`. Apart from the AoS sizes, the data is not checked
    for consistency, to keep this fast: validate the IDSs afterwards if needed.

    Args:
        flat: Map of ``<ids name>.<path with dots>`` to numpy arrays, awkward
            arrays, nested lists or scalars. ``None``, and an empty list in place
            of an array of structures, leave that part of the IDS unset.
        source_version: Data Dictionary version of the data in ``flat``.

    Returns:
        Map of IDS name to the new IDS.

    Raises:
        ValueError: If two entries give an array of structures different
            non-zero lengths.
    """
    wrangled = {}
    factory = IDSFactory(source_version)
    for key in flat:
        ids, location = key.split(".", 1)
        if ids not in wrangled:
            wrangled[ids] = getattr(factory, ids)()
        wrangled[ids] = _recursively_put(location, flat[key], wrangled[ids])
    return wrangled


def _split_location_across_ids(locations: List[str]) -> Dict[str, List[str]]:
    """
    Helper function that groups a list of imas_composer style `locations`
    into IDS-groups
    """
    ids_locations = {}
    for location in locations:
        ids, path = location.split(".", 1)
        if ids not in ids_locations:
            ids_locations[ids] = []
        ids_locations[ids].append(path.replace(".", "/"))
    return ids_locations


def unwrangle(
    locations: List[str],
    ids_dict: Dict[str, IDSToplevel],
    target_version: str | None = None,
) -> Tuple[Dict[str, Union[np.ndarray, object]], List[str]]:
    """Take quantities out of IDSs into a flat dictionary of arrays.

    See :ref:`Flat arrays`.

    Args:
        locations: Quantities to take, as ``<ids name>.<path with dots>``, e.g.
            ``equilibrium.time_slice.profiles_1d.psi``.
        ids_dict: Map of IDS name to IDS.
        target_version: If given, convert the IDSs to this Data Dictionary
            version first. IDSs already in that version are not converted.

    Returns:
        The flat dictionary, mapping each location to a numpy array if the data
        has the same shape in every array of structures element, else to an
        awkward array in which an element without a value is ``None``; and the
        locations that are not filled in the IDS, which are left out.
    """
    flat = {}
    ids_locations = _split_location_across_ids(locations)
    failed_locations = []
    for key in ids_locations:
        ids = ids_dict[key]
        if target_version is not None and parse_dd_version(
            ids._dd_version
        ) != parse_dd_version(target_version):
            ids = convert_ids(ids, target_version)
        tensorizer = IDSTensorizer(ids, ids_locations[key])
        tensorizer.include_coordinate_paths()
        tensorizer.collect_filled_data()
        tensorizer.determine_data_shapes()
        # Add IDS conversion
        for ids_location in ids_locations[key]:
            location = key + "." + ids_location.replace("/", ".")
            try:
                values = tensorizer.awkward_tensorize(ids_location)
            except KeyError:
                failed_locations.append(location)
                continue
            if hasattr(values, "__getitem__"):
                # Not a scalar, e.g. homogenous_time
                try:
                    array = np.asarray(values)
                except ValueError:
                    array = None  # Ragged
                # An object array holds a None for an AoS element without a value
                if array is not None and array.dtype != object:
                    flat[location] = array
                elif ak is not None:
                    flat[location] = ak.Array(values)
                else:
                    raise ImportError(
                        "awkward-array is required to convert non-standard arrays. "
                        "Install it with: pip install imas-python[awkward]"
                    )
            else:
                flat[location] = values
    return flat, failed_locations
