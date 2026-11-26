class Node:

    def __init__(self, key: int):
        self.key = key
        self.left: "Node | None" = None
        self.right: "Node | None" = None
        self.height: int = 1
      
class AVLTree:
    def __init__(self):
        self.root: Node | None = None
    def get_height(self, node: Node | None) -> int:
        if node is None:
            return 0
        return node.height
    def update_height(self, node: Node) -> None:
        node.height = 1 + max(
            self.get_height(node.left),
            self.get_height(node.right),
        )

    def get_balance(self, node: Node | None) -> int:
        if node is None:
            return 0
        return self.get_height(node.left) - self.get_height(node.right)

    def right_rotate(self, y: Node) -> Node:
        x = y.left
        t2 = x.right
        x.right = y
        y.left = t2
        self.update_height(y)
        self.update_height(x)
        return x

    def left_rotate(self, x: Node) -> Node:
        y = x.right
        t2 = y.left
        y.left = x
        x.right = t2
        self.update_height(x)
        self.update_height(y)
        return y

    def insert(self, key: int) -> None:
        self.root = self._insert_recursive(self.root, key)

    def _insert_recursive(self, node: Node | None, key: int) -> Node:
        if node is None:
            return Node(key)
        if key < node.key:
            node.left = self._insert_recursive(node.left, key)
        elif key > node.key:
            node.right = self._insert_recursive(node.right, key)
        else:
            return node

        self.update_height(node)

        balance = self.get_balance(node)
        if balance > 1 and key < node.left.key:
            return self.right_rotate(node)
        if balance < -1 and key > node.right.key:
            return self.left_rotate(node)
        if balance > 1 and key > node.left.key:
            node.left = self.left_rotate(node.left)
            return self.right_rotate(node)
        if balance < -1 and key < node.right.key:
            node.right = self.right_rotate(node.right)
            return self.left_rotate(node)

        return node

    def inorder_traversal(self, node: Node | None = None, is_root: bool = True) -> list[int]:
        if is_root:
            node = self.root
        if node is None:
            return []
        return (
            self.inorder_traversal(node.left, False)
            + [node.key]
            + self.inorder_traversal(node.right, False)
        )

    def print_tree(
        self,
        node: Node | None = None,
        prefix: str = "",
        is_left: bool = True,
        is_root: bool = True,
    ) -> None:
        if is_root:
            node = self.root
        if node is None:
            return
        if node.right:
            new_prefix = prefix + ("│   " if is_left and not is_root else "    ")
            self.print_tree(node.right, new_prefix, False, False)
        connector = "" if is_root else ("└── " if is_left else "┌── ")
        print(f"{prefix}{connector}{node.key} (h={node.height}, bf={self.get_balance(node)})")
        if node.left:
            new_prefix = prefix + ("    " if is_left or is_root else "│   ")
            self.print_tree(node.left, new_prefix, True, False)

if __name__ == "__main__":
    tree = AVLTree()
    elements = [10, 20, 30, 40, 50, 25]
    print(f"Вставка елементів: {elements}\n")
    for el in elements:
        tree.insert(el)
        print(f"Після вставки {el}:")
        tree.print_tree()
        print("-" * 35)
    print(f"Загальна висота дерева: {tree.get_height(tree.root)}")
    print(f"Відсортований обхід (In-order): {tree.inorder_traversal()}")
