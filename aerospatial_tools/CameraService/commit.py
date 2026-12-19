"""Resource admission and checkpoint transition coordination."""
from dataclasses import dataclass


@dataclass
class CommitCoordinator:
    checkpoint: object
    resource_check: object
    serialize: object
    generation: int

    def admit(self):
        if self.resource_check is not None:
            self.resource_check()

    def commit(self, estimator, calibration, response, deadline):
        if self.checkpoint is not None:
            checks = {} if self.resource_check is None else {"precommit_check": self.resource_check}
            self.generation = self.checkpoint.commit(
                self.generation, self.serialize(estimator, calibration), response,
                deadline_ns=deadline, **checks)
