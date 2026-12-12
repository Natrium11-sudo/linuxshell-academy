# Maintainer: Natrium11-sudo
#
# Build the package from the project checkout: `makepkg -si` in this directory.
# For an AUR upload, replace the empty source array with a release tarball:
#   source=("$pkgname-$pkgver.tar.gz::https://example.org/$pkgname/archive/v$pkgver.tar.gz")
# and add its checksum.
pkgname=linuxshell-academy
pkgver=0.1.0
pkgrel=1
pkgdesc="Offline terminal learning app for Linux with a simulated, safe shell"
arch=('any')
url="https://github.com/Natrium11-sudo/linuxshell-academy"
license=('MIT')
depends=('python' 'python-textual' 'python-yaml')
makedepends=('python-build' 'python-installer' 'python-wheel' 'python-pytest')
source=()
sha256sums=()

build() {
  cd "$startdir"
  python -m build --wheel --no-isolation
}

check() {
  cd "$startdir"
  python -m pytest -q
}

package() {
  cd "$startdir"
  python -m installer --destdir="$pkgdir" dist/*.whl
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
  install -Dm644 README.md "$pkgdir/usr/share/doc/$pkgname/README.md"
}
