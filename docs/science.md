# Scientific conventions
Ray coordinates are (z,x) in metres; directions unit norm. Optical path length accumulates n times geometric distance, not group delay. Fresnel splitting preserves separate s and p powers and tracks escape, absorption, detection, pruning and unresolved work. Planar rays do not imply 3-D irradiance or complex optical phase. Thin lenses use paraxial slope changes; large angles are flagged.

ABCD uses (x,nθ), ordered rightmost-first. Free space B=d/n; lens C=-n/f. Virtual image and afocal cases are explicit.

Scalar fields are complex128 in (ny,nx) order, centered even grids, vacuum wavelength and exp(-iωt). scipy.fft uses physical integral scaling dx dy. ASM and Fresnel use periodic computational windows; padding and crop losses are explicit. Fraunhofer uses X=λzf_x and 1/(iλz) scaling, terminal plane. Focal-plane model references the front focal plane of an ideal lens. No alias-free or Maxwell claim. Mask loss and spectral loss are distinct. Sampling warnings are heuristic; refine window and pitch independently.

Jones vectors use a fixed transverse x,y frame. Stokes S3=2 Im(conj(Ex) Ey); (1,i)/sqrt(2) is positive. Unpolarized input is an incoherent orthogonal ensemble. No coherent ray interference, automatic ray-to-wave conversion, complex material coatings or arbitrary 3-D polarization.

All animations are explanatory reveals or recomputed parameter samples, not optical-time movies. The initial software is exploratory, not an instrument certification or eye-safety assessment.
