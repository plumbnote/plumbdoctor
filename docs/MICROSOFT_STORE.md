# Microsoft Store (MSIX)

The Windows app is not code-signed. Instead, every release build also makes an **unsigned MSIX**
package for the Microsoft Store, which certifies and signs it for free. An unsigned MSIX cannot be
installed directly, so it is a workflow artifact (`plumbdoctor-msix`), not a release asset.

How the package is made: `release.yml` builds the PyInstaller folder (`packaging/build.ps1`), then
`packaging/make_msix.py` adds `AppxManifest.xml` (from `packaging/msix/AppxManifest.xml`) and logos
made from `packaging/plumbdoctor.ico`, and packs it with `makeappx.exe` from the Windows SDK. The
package version is the app version plus `.0` (1.2.0 becomes `1.2.0.0`).

## Submit it

1. Open a free individual developer account in [Partner Center](https://partner.microsoft.com/dashboard)
   and reserve the app name **PlumbDoctor**.
2. In Partner Center, open **Product management > Product identity** and copy the three values into
   the repository variables (GitHub: Settings > Secrets and variables > Actions > Variables):
   - `MSIX_IDENTITY_NAME` = `Package/Identity/Name`
   - `MSIX_PUBLISHER` = `Package/Identity/Publisher` (starts with `CN=`)
   - `MSIX_PUBLISHER_DISPLAY_NAME` = `Package/Properties/PublisherDisplayName`

   Unset, they default to `Plumbnote.PlumbDoctor`, `CN=Plumbnote` and `Plumbnote`, which the Store
   rejects; set them before the release you submit.
3. Run the **Release** workflow (push the version tag, or run it by hand), open the run, and download
   the `plumbdoctor-msix` artifact. Unzip it to get `plumbdoctor.msix`.
4. In Partner Center, create a submission, upload `plumbdoctor.msix` under **Packages**, fill in the
   Store listing, and submit it for certification.

To build the package locally after `packaging/build.ps1`: `pip install pillow`, then
`python packaging/make_msix.py` (writes `msix/plumbdoctor.msix`; needs the Windows SDK).
