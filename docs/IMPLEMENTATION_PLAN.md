# Implementation plan

1. Build the dataset vertical slice with signed upload, asynchronous CSV analysis, and conditional state transitions. Exercise it through the API and S3 event handler with local AWS test doubles.
2. Connect the React dashboard to Entra and the API. Add opt-in completion analytics, a sample CSV, and frontend quality gates.
3. Validate both Terraform stacks and the package and deploy scripts locally. Add main-branch manual deployment and push/PR CI.
4. After a human bootstraps access, run a cloud plan, deploy, capture evidence against the requirements, and rehearse the 10-minute demo.
