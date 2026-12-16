# The polkit policy expects the helpers in /usr/lib/wireguard-gui, so keep PREFIX=/usr.
PREFIX  ?= /usr
DESTDIR ?=
VERSION := 1.3.0
LIBDIR  := $(PREFIX)/lib/wireguard-gui
SHARE   := $(PREFIX)/share
APPID   := io.github.DeltaSoft_Amiga.WireGuardGUI

.PHONY: all install uninstall deb rpm dist clean check

all:
	@echo "Targets: install, uninstall, deb, rpm, dist, check"

check:
	python3 -m py_compile wireguard_gui/*.py helpers/wg-gui-helper helpers/wg-gui-status bin/wireguard-gui

install:
	install -Dm755 bin/wireguard-gui             $(DESTDIR)$(PREFIX)/bin/wireguard-gui
	install -Dm644 -t $(DESTDIR)$(LIBDIR)/wireguard_gui wireguard_gui/*.py
	install -Dm755 helpers/wg-gui-helper         $(DESTDIR)$(LIBDIR)/wg-gui-helper
	install -Dm755 helpers/wg-gui-status         $(DESTDIR)$(LIBDIR)/wg-gui-status
	install -Dm644 data/$(APPID).desktop         $(DESTDIR)$(SHARE)/applications/$(APPID).desktop
	install -Dm644 data/$(APPID).metainfo.xml    $(DESTDIR)$(SHARE)/metainfo/$(APPID).metainfo.xml
	install -Dm644 data/io.github.deltasoft-amiga.wireguardgui.policy $(DESTDIR)$(SHARE)/polkit-1/actions/io.github.deltasoft-amiga.wireguardgui.policy
	install -Dm644 data/50-wireguard-gui.rules   $(DESTDIR)$(SHARE)/polkit-1/rules.d/50-wireguard-gui.rules
	install -Dm644 -t $(DESTDIR)$(SHARE)/icons/hicolor/scalable/apps data/icons/hicolor/scalable/apps/*.svg

uninstall:
	rm -f  $(DESTDIR)$(PREFIX)/bin/wireguard-gui
	rm -rf $(DESTDIR)$(LIBDIR)
	rm -f  $(DESTDIR)$(SHARE)/applications/$(APPID).desktop
	rm -f  $(DESTDIR)$(SHARE)/metainfo/$(APPID).metainfo.xml
	rm -f  $(DESTDIR)$(SHARE)/polkit-1/actions/io.github.deltasoft-amiga.wireguardgui.policy
	rm -f  $(DESTDIR)$(SHARE)/polkit-1/rules.d/50-wireguard-gui.rules
	rm -f  $(DESTDIR)$(SHARE)/icons/hicolor/scalable/apps/$(APPID).svg
	rm -f  $(DESTDIR)$(SHARE)/icons/hicolor/scalable/apps/wireguard-gui-active.svg
	rm -f  $(DESTDIR)$(SHARE)/icons/hicolor/scalable/apps/wireguard-gui-inactive.svg
	rm -f  $(DESTDIR)$(SHARE)/icons/hicolor/scalable/apps/wireguard-gui-warning.svg

deb:
	sh packaging/debian/build-deb.sh $(VERSION)

rpm: dist
	mkdir -p $(HOME)/rpmbuild/SOURCES
	cp dist/wireguard-gui-$(VERSION).tar.gz $(HOME)/rpmbuild/SOURCES/
	rpmbuild -bb packaging/rpm/wireguard-gui.spec

dist:
	mkdir -p dist
	if git rev-parse --git-dir >/dev/null 2>&1; then \
	    git archive --prefix=wireguard-gui-$(VERSION)/ -o dist/wireguard-gui-$(VERSION).tar.gz HEAD; \
	else \
	    tar --transform 's,^\.,wireguard-gui-$(VERSION),' --exclude=./dist --exclude=./build \
	        --exclude=./.git --exclude='__pycache__' -czf dist/wireguard-gui-$(VERSION).tar.gz .; \
	fi

clean:
	rm -rf build dist wireguard_gui/__pycache__
