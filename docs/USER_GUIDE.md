# REVERSE   /   User guide
### Windows x64   ·   1.0.0
REVERSE tests possible histories against available records. It keeps observations, claims, assumptions and estimates separate. This academic prototype has no established operational forensic validity.

## 1   Start safely
Extract the entire Portable ZIP to a local folder. Leave the two applications together with _internal. You do not need Python or an internet connection. This release is unsigned. Verify its origin and checksum before running it. Follow local security policy if Windows blocks it.

### For a class demonstration
Double-click REVERSE Demo.exe. Look for DEMO MODE and five fictional investigations. Close and reopen to reset the temporary catalog. Exported files remain on your computer.

### For a persistent investigation
Double-click REVERSE.exe. The first launch creates a local database. An existing catalog reopens automatically. Before any upgrade, close the application and back up the entire data folder. Keep only one instance open per catalog.

## 2   Build a case
Select New investigation, enter a title, domain, incident information and description, then save. Open the case by double-clicking it. Overview shows what is known, which analyses are available and which questions need attention. Add notes with Add note. Use Edit investigation to correct metadata. Archiving preserves the history.

### Evidence and reliability
Use Evidence, then Import evidence. Choose a local file and enter one stable source identifier per acquisition. Preview and confirm. Record derivations rather than declaring a copy independent. Verify integrity before interpretation. A file check concerns the stored bytes and parsed values. It cannot validate a witness account.

Select a document and choose Review provenance. Enter justification, source reliability, observations and limitations. A reviewed document can support a qualitative claim. It never becomes a physical measurement by that decision. Record disputes and exclusions explicitly.

## 3   Examine the chronology
In Timeline, add or edit an event. Record occurrence bounds, source, links and information availability separately. An exact occurrence has matching bounds. Leave unknown periods explicit. Filter by elapsed time, use Go or play the sequence. Do not infer absence from a gap.

Open Evidence Graph. Select a node or relationship to read its references. Add a relationship with endpoints, type and justification. Review the link independently. A pending or disputed assertion cannot establish confirmed support. A path indicates connectivity and does not prove causation.

## 4   Estimate and compare
### Aviation
Use independent observations in one local east, north and up frame. CSV columns are sensor_id,t_s,axis,value_m,sigma_m. JSON rows contain seconds, axis E, N or U, metres and positive standard uncertainty in metres. Do not combine different epochs.

Select sources in Reconstruction, set the time grid and precision limit, then run. Retrospective uses selected evidence. Chronological also requires receipt and observation by the cutoff. Unknown availability is excluded in that mode. In History, compare two runs after changing a selection. Use Analysis for residuals and conditioning.

### Industrial
In Reconstruction import CSV with t_s,temperature_C,sigma_C. Supply the known ambient temperature in degrees Celsius. Omit missing readings. Fit the model and inspect residuals. A single transient can constrain effective heating and cooling rates without identifying a unique cause.

### Uncertainty and feasibility
A pointwise 95% interval describes model uncertainty at one time under stated assumptions. It does not certify the whole path. Check support, extrapolation and diagnostics. Respect rejected fits.

In Hypotheses, Travel feasibility tests two event intervals against distance, speed and travel bounds. Change an assumption to preview the result, then save the test. Overlap alone cannot establish identity or guilt.

## 5   Compare explanations
Use Hypotheses, Model editor. Enter alternatives, assumptions, justifications, evidence for and against, and missing observations. Include an unknown alternative when appropriate. Keep qualitative mode unless justified probabilities are available.

Bayesian mode needs priors summing to one and a mutually exclusive, exhaustive set. Document the basis of each likelihood. Combine shared acquisitions in a joint block. Separate blocks require an explicit conditional independence argument. Enter candidate outcomes and a distribution summing to one for each alternative. Save before closing.

Compare displays prior, posterior and sensitivity. Evidence Gaps ranks expected uncertainty reduction in bits or per unit cost. A high ranking describes an expected benefit under the model. It does not predict the outcome of a future observation.

## 6   Export and protect the record
Use Reports, refresh preview, then Export HTML or Export PDF. Confirm the case, synthetic label, run IDs and review decisions. Reports and backups are plaintext. Store them in an access-controlled location. Reports cannot restore a catalog.

### Back up the portable application data
Close all REVERSE windows. In File Explorer enter %LOCALAPPDATA%\REVERSE and copy the entire folder to a new dated backup outside the installation. Keep cases.sqlite3 and any sidecar files together. Never copy a live database this way.

To recover, close REVERSE, preserve the current folder under a new name, then copy the backed-up folder into the original location. Open REVERSE.exe and check case counts, history and integrity. Keep both copies until verified. The source CLI also offers verified SQLite snapshots and restoration to a new file.

### Troubleshooting
If startup fails, confirm full extraction and write access to the local data directory. Check startup.log there when available. If no cases appear, check the demo banner and Windows account. For a failed integrity check, preserve the original data and investigate the mismatch. Never edit database rows to force acceptance. If a chart is unavailable, check that a successful run exists. Scroll inside compact views for additional controls.