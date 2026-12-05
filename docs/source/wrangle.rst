.. _`Flat arrays`:

Converting IDSs to and from flat arrays
=======================================

:py:func:`imas.wrangler.unwrangle` takes quantities out of IDSs into a flat
dictionary of arrays, one array per quantity, with the arrays of structures
(AoS) of the IDS as the leading dimensions. :py:func:`imas.wrangler.wrangle`
does the reverse. Data with a different number of elements per AoS element
(ragged data) becomes an `awkward array <https://awkward-array.org>`_, which
needs the ``awkward`` extra:

.. code-block:: bash

    pip install imas-python[awkward]

A key of the flat dictionary is the IDS name followed by the path of the
quantity, with dots instead of slashes and without AoS indices, for example
``equilibrium.time_slice.profiles_1d.psi``.


From IDSs to flat arrays
------------------------

.. code-block:: python

    import numpy as np

    import imas
    from imas.wrangler import unwrangle

    factory = imas.IDSFactory("3.41.0")
    equilibrium = factory.equilibrium()
    equilibrium.ids_properties.homogeneous_time = imas.ids_defs.IDS_TIME_MODE_HOMOGENEOUS
    equilibrium.time = [0.1, 0.2]
    equilibrium.time_slice.resize(2)
    for time_slice in equilibrium.time_slice:
        time_slice.profiles_1d.psi = np.linspace(0.0, 1.0, 5)

    flat, failed = unwrangle(
        ["equilibrium.time", "equilibrium.time_slice.profiles_1d.psi"],
        {"equilibrium": equilibrium},
    )
    flat["equilibrium.time_slice.profiles_1d.psi"].shape  # (2, 5)

The second dictionary argument maps IDS names to the IDSs. ``failed`` lists the
requested quantities that are not filled in the IDS; they are left out of
``flat``.

Data of the same shape in every AoS element comes back as a numpy array. Data
that is ragged, or missing in some AoS elements, comes back as an awkward
array, in which an AoS element without a value is ``None``:

.. code-block:: python

    magnetics = factory.magnetics()
    magnetics.ids_properties.homogeneous_time = imas.ids_defs.IDS_TIME_MODE_HOMOGENEOUS
    magnetics.time = [0.0]
    magnetics.b_field_pol_probe.resize(3)
    magnetics.b_field_pol_probe[0].area = 1e-4
    magnetics.b_field_pol_probe[2].area = 2e-4
    magnetics.flux_loop.resize(2)
    magnetics.flux_loop[0].position.resize(1)
    magnetics.flux_loop[1].position.resize(3)
    for flux_loop in magnetics.flux_loop:
        for position in flux_loop.position:
            position.r = 1.5

    flat, failed = unwrangle(
        [
            "magnetics.b_field_pol_probe.area",
            "magnetics.flux_loop.position.r",
            "magnetics.flux_loop.flux.data",
        ],
        {"magnetics": magnetics},
    )
    flat["magnetics.b_field_pol_probe.area"]  # [0.0001, None, 0.0002], type 3 * ?float64
    flat["magnetics.flux_loop.position.r"]  # [[1.5], [1.5, 1.5, 1.5]], type 2 * var * float64
    failed  # ['magnetics.flux_loop.flux.data']

Pass ``target_version`` to convert the IDSs to another Data Dictionary version
first, see :ref:`Conversion of IDSs between DD versions`. IDSs already in that version are not
converted.


From flat arrays to IDSs
------------------------

:py:func:`imas.wrangler.wrangle` builds new IDSs from a flat dictionary. The
flat dictionary does not say which Data Dictionary version it is in, so
``source_version`` is required:

.. code-block:: python

    from imas.wrangler import wrangle

    flat = {
        "magnetics.ids_properties.homogeneous_time": 1,
        "magnetics.time": np.array([0.0]),
        "magnetics.b_field_pol_probe.area": [1e-4, None, 2e-4],
        "magnetics.flux_loop.position.r": [[1.5], [1.5, 1.5, 1.5]],
    }
    magnetics = wrangle(flat, source_version="3.41.0")["magnetics"]
    len(magnetics.flux_loop[1].position)  # 3
    magnetics.b_field_pol_probe[1].area.has_value  # False

The values can be numpy arrays, awkward arrays or nested lists. ``None``, and an
empty list in place of an AoS, leave that part of the IDS unset, so the output
of :py:func:`~imas.wrangler.unwrangle` can be wrangled back. Two quantities that
give one AoS different non-zero lengths raise a ``ValueError``. Apart from that,
:py:func:`~imas.wrangler.wrangle` does not check the consistency of the data:
validate the IDSs afterwards if needed, see :ref:`IDS validation`.
