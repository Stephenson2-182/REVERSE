# Mathematical foundations

Proposed methods for synthetic data. All uncertainty statements are conditional on the declared observation and motion models.

## Measurements and time

Let $x$ be unknown parameters, $F$ the forward map evaluated at the observed channels and times, $y$ the vector of measurements and $\epsilon$ their errors.

$$y=F(x)+\epsilon,\qquad E[\epsilon]=0,\quad \mathrm{Cov}(\epsilon)=\Sigma.$$

Missing rows are omitted from both the map and covariance. This assumes missingness is ignorable. A sensor that fails preferentially under extreme motion needs a selection model or explicit sensitivity analysis. Repeated copies of a reading contribute one observation.

Later synchronize clock $s$ by $t=a_s+b_s(t_s-t_{s0})$ with offset $a_s$ and positive rate $b_s$. Anchor a reference clock and use shared markers. One marker cannot identify both offset and drift. For independent timing error with covariance $C_t$, first-order effective covariance is $\Sigma+J_t C_t J_t^T$ where $J_t$ differentiates predictions with respect to time. Shared clock errors induce off-diagonal terms. Large errors require joint estimation or marginalization. Assert strict precedence only when one upper time bound is below the other lower bound or a reviewed constraint establishes it.

## Baseline and solution

Use a local Cartesian east, north, up frame in metres and seconds. Over a short steady segment net acceleration is approximated by zero. This is a kinematic model of balanced flight, unsuitable for abrupt maneuvers, impact or force attribution.

$$x=(p_0,v),\qquad p(t)=p_0+vt,\qquad A_i=[e_{k_i}^T,\ t_i e_{k_i}^T].$$

Here $p_0,v$ are three-vectors at the declared epoch and $e_{k_i}$ selects the observed axis. Thus $F(x)=Ax$. Start with independent Gaussian errors of known variance $\sigma_i^2$ and exact times. More generally for feasible set $D$ solve

$$\hat x=\arg\min_{x\in D}(F(x)-y)^T W(F(x)-y)+\lambda R(x),\qquad W=\Sigma^{-1}.$$

$R$ is a dimensionless regularizer such as squared deviations from a reference divided by squared physical scales. $\lambda\ge0$ sets its strength. The baseline uses all of real six-space and zero penalty. Any later bounds or penalties must be justified independently of held-out truth. Report sensitivity and whether constraints dominate the result.

Factor $\Sigma=LL^T$ and solve the whitened system $B=L^{-1}A,\ z=L^{-1}y$ by QR or SVD using triangular solves. Center times and scale columns for numerical stability. Transform estimates and covariance back to the original epoch and units. Avoid forming normal equations for the solve.

Each axis needs two distinct times. Inspect singular values after documented scaling, using $\max(n,6)\epsilon_{\rm machine}s_{\max}$ as a starting numerical rank threshold for $n$ rows. Rank below six implies non-uniqueness. Short baselines can give full rank and unusably wide intervals. Report singular spectrum, time span and interval widths. Enforce the predeclared precision gate in [validation](VALIDATION.md). A penalty cannot supply missing observational information.

## Diagnostics and uncertainty

For full rank and known covariance, $C=(B^TB)^{-1}$ is the estimator covariance in original coordinates when $B$ uses original columns. Compute it via the decomposition. For $H(t)=[I,tI]$, fitted position covariance is $HCH^T$. Marginal Gaussian 95% intervals use 1.96 standard errors. These are pointwise mean intervals. Prediction of a new independent measurement adds its noise variance. Simultaneous coverage needs separate calibration.

Under the baseline, squared whitened residual norm follows $\chi^2_{n-6}$ for $n>6$. Inspect residuals over time and by sensor for curvature, bias and dependence. Zero degrees of freedom precludes residual validation. A small residual alone cannot prove the motion model.

## Extensions and competing explanations

For piecewise motion integrate $\dot p=v,\ m\dot v=\sum f$ for positive mass $m$ and declared forces $f$. Start with prescribed acceleration segments and compare against analytic limits. Check solver tolerance refinement around switches. Use bounded nonlinear least squares, multiple starts, Jacobian rank and profile likelihoods. A change point outside the observed window or an unknown bias confounded with initial position may be unidentifiable.

For hypothesis $h$ define a proper prior $\pi_h(x)$ and prior mass $q_h$. With likelihood $l_h=p(y\mid x,h)$ including covariance normalization,

$$Z_h=\int l_h\pi_h\,dx,\quad p(x\mid y,h)=l_h\pi_h/Z_h,\quad p(h\mid y)=q_h Z_h/\sum_j q_j Z_j.$$

Use identical evidence selections and account for shared latent errors once. Semantic matches supply review candidates only. Validate analytic cases before Monte Carlo. Propagate joint draws through trajectories, report simulation error, effective sample size where relevant, prior sensitivity and posterior predictive discrepancies. Poor fit across all candidates warrants an unresolved result even if one dominates relatively.

For discrete hypothesis variable $H$ and proposed measurement $Z$ under design $d$, Shannon entropy is $S(H)=-\sum p_h\log_2 p_h$ with zero terms omitted. Conditional entropy averages posterior entropy over predictive outcomes. Expected gain in bits is

$$I(H;Z\mid y,d)=S(H\mid y)-E_{Z\mid y,d}[S(H\mid y,Z,d)].$$

Integrate over measurement noise and missing outcomes. Compare feasible designs with stated costs and simulation error. A redundant observation should yield zero incremental information if already determined by the data.

## Implemented Phase 2 specialization

For observed scalar i let the row of H be [eᵀ, tᵢ eᵀ] for the relevant ENU unit vector. Only present coordinates supply rows. For independent errors with known standard deviations, divide row and value by σᵢ. With c the midpoint of observed times and h = max(1 second, half the span), use τ = (t − c)/h. The transformed parameters are β = [p(c), h v]. Let B be the whitened design in τ and z the whitened measurements.

Compute the thin SVD B = U S Vᵀ. With F = V diag(1/sᵢ), the least-squares solution is β̂ = F Uᵀ z. The residual is orthogonal to the column space by projection. The epoch transform is T = [[I, −(c/h)I], [0, I/h]]. Then θ̂ = T β̂. Whitened errors have unit covariance, so Cov(θ̂) = T F Uᵀ U Fᵀ Tᵀ = (TF)(TF)ᵀ. Known variances require no residual variance multiplier. No normal matrix is inverted.

Use row norms of [I, τI]F for pointwise mean standard errors, avoiding cancellation at large offsets. Multiply by Φ⁻¹(0.975) for marginal 95% half-widths. Add the new independent measurement variance before taking a square root for a future noisy reading. None of these intervals provides simultaneous path coverage.

Structural rank sums min(2, distinct times) over axes. Numerical rank uses max(n,6) times double precision epsilon times the largest singular value. A structurally complete but numerically deficient design or scaled condition number above 1/√epsilon (about 6.71 × 10⁷) is refused as ill-conditioned. This heuristic guards against losing roughly half the digits under perturbation. Conditioning depends on the selected scaling. A separate precision gate tests physical usefulness.

## Phase 3 reliability gates

For each axis j record the observed interval [min tⱼ,max tⱼ]. Flag any query outside that closed interval, including the initial epoch separately. With centered WLS factor F and row gⱼ(t) of [I,τI], the fitted mean marginal 95% half-width is 1.959964 ‖gⱼ(t)F‖₂. Equivalently, its squared standard error is 1/Σw + (t − weighted mean time)²/Σ[w(tᵢ − weighted mean time)²] using axis-specific inverse variance weights. Extrapolation amplifies slope uncertainty even if the centered system is well conditioned.

The configurable default half-width budget is 15 m per axis. This synthetic resolution requirement asks that the fitted 95% half-width fit within one nominal standard deviation of the least precise baseline sensor. It is a design choice, not an operational tolerance. Fit validity, initial parameter precision and requested point precision are reported separately. Combined publication requires all requested points and the epoch to pass. No truth enters this decision. These are marginal model-based intervals and do not include motion-model error.

Independent-error WLS assumes separate information per row. Repeating every row k times multiplies the nominal information matrix by k and shrinks reported standard errors by √k without providing new information. Case selection removes known lineage duplicates before whitening. Equal values alone cannot establish dependence. Source identity, sensor, exact time and axis define a scalar record in these fixtures. Unresolved conflicts or shared derivation need review. The numerical API expects already screened rows and cannot infer hidden correlations.
