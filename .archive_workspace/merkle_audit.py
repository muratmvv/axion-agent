import hashlib

class MerkleAuditLog:
    def __init__(self):
        self.events = []
        self.root = None

    def append(self, event_data):
        leaf_hash = self._hash_leaf(event_data)
        self.events.append(leaf_hash)
        self._update_root()

    def _hash_leaf(self, data):
        return hashlib.sha256(b'\x00' + data).hexdigest()

    def _hash_internal(self, left, right):
        return hashlib.sha256(b'\x01' + left.encode() + right.encode()).hexdigest()

    def _update_root(self):
        self.root = self._compute_merkle_root()

    def _compute_merkle_root(self):
        if not self.events:
            return None

        hashes = [hashlib.sha256(b'\x00' + event.encode()).hexdigest() for event in self.events]

        while len(hashes) > 1:
            if len(hashes) % 2 != 0:
                hashes.append(hashes[-1])

            new_hashes = []
            for i in range(0, len(hashes), 2):
                left = hashes[i]
                right = hashes[i + 1]
                new_hashes.append(self._hash_internal(left, right))

            hashes = new_hashes

        return hashes[0]

    def get_proof(self, index):
        proof = []
        current_hash = self.events[index]
        level = 0

        while current_hash != self.root:
            sibling_index = (index // (2 ** level)) ^ 1
            sibling_hash = self.events[sibling_index] if sibling_index < len(self.events) else current_hash
            proof.append((sibling_hash, 'left' if index % 2 == 0 else 'right'))
            current_hash = self._hash_internal(current_hash, sibling_hash)
            level += 1

        return proof

    @staticmethod
    def verify_proof(event_data, proof, expected_root):
        current_hash = MerkleAuditLog._hash_leaf(event_data)

        for sibling_hash, position in proof:
            if position == 'left':
                current_hash = MerkleAuditLog._hash_internal(sibling_hash, current_hash)
            else:
                current_hash = MerkleAuditLog._hash_internal(current_hash, sibling_hash)

        return current_hash == expected_root
