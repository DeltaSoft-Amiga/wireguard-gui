# Used by Fedora COPR ("make srpm" build method): builds the source RPM from
# the spec, downloading the release tarball named in Source0.
SPEC := packaging/rpm/wireguard-gui.spec

srpm:
	dnf -y install rpmdevtools
	spectool -g -C $(outdir) $(SPEC)
	rpmbuild -bs --define "_sourcedir $(outdir)" --define "_srcrpmdir $(outdir)" $(SPEC)
