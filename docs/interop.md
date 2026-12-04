# Neutral exchange v1.0
Standalone ZIP bundles use schema aether.exchange/1.0, producer/version, kind, source configuration hash, run ID, assumptions, explicit datasets and SHA-256 integrity. Complex fields preserve centered node sampling, shape y,x, physical pitch, vacuum wavelength, medium index, transverse frame, normalization and complex128 data. Sampled curves contain coordinate and intensity in an explicit unit/pitch contract. Research capsules include the actual run manifest, CSV, SVG, PNG and optional NPZ. All paths are relative and safe; duplicate paths, path traversal, symlinks, oversized compressed content and wrong hashes reject. No executable project content. These are standalone fixtures for Grid, MathStudio and Scholar, not live integrations.

    aetheroptics exchange-export outputs/young --plane screen --kind field --out field.zip
    aetheroptics exchange-export outputs/young --plane screen --kind series --out profile.zip
    aetheroptics exchange-export outputs/young --kind capsule --out capsule.zip
    aetheroptics exchange-inspect field.zip
